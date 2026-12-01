import calendar
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from gestion.permisos import requiere_permiso, solo_clientes

from .disponibilidad import formato_hora
from .emails import enviar_confirmacion
from .forms import CitaForm, ReprogramarForm
from .models import ESTADOS_ACTIVOS, Cita, DiaNoLaborable
from .services import (
    HoraOcupada, VehiculoYaAgendado, crear_cita, franjas_disponibles, motivo_sin_franjas, reprogramar_cita,
)

MESES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
DIAS_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def solo_personal(vista):
    """Compatibilidad: cualquier persona del personal con acceso al panel.
    Para pantallas nuevas usa gestion.permisos.requiere_permiso("app.permiso")."""
    return requiere_permiso()(vista)


@solo_clientes
@login_required
def agendar(request):
    form = CitaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            cita = crear_cita(
                request.user,
                tipo=d["tipo"],
                marca=d["marca"],
                modelo=d["modelo"],
                anio=d["anio"],
                falla=d["falla"],
                fecha=d["fecha"],
                hora=d["hora"],
            )
        except VehiculoYaAgendado as e:
            form.add_error("fecha", str(e))
        except HoraOcupada as e:
            form.add_error("hora", str(e))
        else:
            enviar_confirmacion(cita)
            messages.success(request, "¡Tu cita quedó confirmada! Te enviamos los detalles al correo.")
            return redirect("cuentas:panel")
    return render(request, "citas/agendar.html", {"form": form, "vehiculos": request.user.vehiculos.all()})


@solo_clientes
@login_required
@require_GET
def franjas(request):
    """Horas disponibles de un día (la web las pide al elegir la fecha)."""
    try:
        fecha = date.fromisoformat(request.GET.get("fecha", ""))
    except ValueError:
        return JsonResponse({"franjas": [], "mensaje": "Fecha no válida."}, status=400)

    duracion, excluir = settings.CITAS["DURACION_MIN"], None
    cita_id = request.GET.get("cita", "")
    if cita_id.isdigit():
        cita = Cita.objects.filter(pk=int(cita_id), cliente=request.user).first()
        if cita:
            duracion, excluir = cita.duracion_min, cita.pk

    horas = franjas_disponibles(fecha, duracion, excluir)
    return JsonResponse(
        {
            "franjas": [{"valor": h.strftime("%H:%M"), "texto": formato_hora(h)} for h in horas],
            "mensaje": "" if horas else motivo_sin_franjas(fecha),
        }
    )


@solo_clientes
@login_required
def reprogramar(request, pk):
    cita = get_object_or_404(Cita.objects.select_related("vehiculo"), pk=pk, cliente=request.user)
    if not cita.cliente_puede_modificar():
        messages.error(
            request,
            "Esta cita ya no se puede cambiar desde la web. Escríbenos por WhatsApp.",
        )
        return redirect("cuentas:panel")

    form = ReprogramarForm(request.POST or None, duracion=cita.duracion_min, cita_id=cita.pk)
    if request.method == "POST" and form.is_valid():
        try:
            reprogramar_cita(cita, form.cleaned_data["fecha"], form.cleaned_data["hora"])
        except VehiculoYaAgendado as e:
            cita.refresh_from_db()
            form.add_error("fecha", str(e))
        except HoraOcupada as e:
            cita.refresh_from_db()
            form.add_error("hora", str(e))
        else:
            enviar_confirmacion(cita)
            messages.success(request, "Tu cita se reprogramó. Te enviamos los nuevos detalles al correo.")
            return redirect("cuentas:panel")
    return render(request, "citas/reprogramar.html", {"form": form, "cita": cita})


@solo_clientes
@login_required
@require_POST
def cancelar(request, pk):
    cita = get_object_or_404(Cita, pk=pk, cliente=request.user)
    if not cita.cliente_puede_modificar():
        messages.error(
            request,
            "Esta cita ya no se puede cancelar desde la web. Escríbenos por WhatsApp.",
        )
    else:
        cita.estado = Cita.Estado.CANCELADA
        cita.save(update_fields=["estado", "actualizada"])
        messages.success(request, "Tu cita fue cancelada.")
    return redirect("cuentas:panel")


@requiere_permiso("citas.view_cita")
def calendario(request):
    """Calendario mensual de citas para el personal del taller."""
    hoy = timezone.localdate()
    try:
        primero = date(int(request.GET.get("anio", hoy.year)), int(request.GET.get("mes", hoy.month)), 1)
    except (TypeError, ValueError):
        primero = hoy.replace(day=1)
    anio, mes = primero.year, primero.month

    filas = calendar.Calendar(firstweekday=0).monthdatescalendar(anio, mes)
    desde, hasta = filas[0][0], filas[-1][-1]

    conteo = {
        fila["fecha"]: fila["n"]
        for fila in Cita.objects.filter(fecha__range=(desde, hasta), estado__in=ESTADOS_ACTIVOS)
        .order_by()
        .values("fecha")
        .annotate(n=Count("id"))
    }
    no_laborables = set(
        DiaNoLaborable.objects.filter(fecha__range=(desde, hasta)).values_list("fecha", flat=True)
    )
    horario = settings.CITAS["HORARIO"]

    try:
        seleccionado = date.fromisoformat(request.GET.get("dia", ""))
    except ValueError:
        seleccionado = hoy if (hoy.year, hoy.month) == (anio, mes) else primero

    semanas = [
        [
            {
                "fecha": d,
                "n": conteo.get(d, 0),
                "del_mes": d.month == mes,
                "cerrado": d.weekday() not in horario or d in no_laborables,
                "hoy": d == hoy,
                "seleccionado": d == seleccionado,
            }
            for d in fila
        ]
        for fila in filas
    ]
    citas_dia = (
        Cita.objects.filter(fecha=seleccionado)
        .select_related("cliente", "vehiculo")
        .order_by("hora")
    )
    return render(
        request,
        "citas/calendario.html",
        {
            "semanas": semanas,
            "dias_cortos": DIAS_CORTOS,
            "titulo_mes": f"{MESES[mes].capitalize()} {anio}",
            "anterior": (primero - timedelta(days=1)).replace(day=1),
            "siguiente": (primero + timedelta(days=32)).replace(day=1),
            "seleccionado": seleccionado,
            "citas_dia": citas_dia,
            "capacidad": settings.CITAS["CAPACIDAD"],
            "seccion": "citas",
        },
    )
