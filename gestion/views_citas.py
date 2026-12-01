"""Citas en el panel: detalle, posponer, confirmar, completar y cancelar.

Ver una cita pide citas.view_cita; cualquier acción pide citas.change_cita (el Supervisor no lo tiene).
El calendario es la misma vista de siempre (citas.views.calendario), montada en /gestion/citas/.
"""
from datetime import date

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from citas.disponibilidad import formato_hora
from citas.forms import PosponerForm
from citas.models import Cita
from citas.services import (
    CitaNoModificable, HoraOcupada, VehiculoYaAgendado, cancelar_cita_taller, completar_cita, confirmar_cita,
    franjas_para_personal, posponer_cita,
)

from .permisos import requiere_permiso

VER, CAMBIAR = "citas.view_cita", "citas.change_cita"


def _cita(pk):
    return get_object_or_404(Cita.objects.select_related("cliente", "vehiculo"), pk=pk)


def _al_dia(cita):
    """Volver al calendario en el día de la cita."""
    f = cita.fecha
    return f"{reverse('gestion:citas')}?anio={f.year}&mes={f.month}&dia={f:%Y-%m-%d}"


def _avisar_correo(request, enviado):
    if enviado:
        messages.success(request, "Se avisó al cliente por correo.")
    else:
        messages.warning(request, "No se pudo enviar el correo al cliente. Avísale por WhatsApp.")


@requiere_permiso(VER)
def detalle(request, pk):
    cita = _cita(pk)
    historial = (
        Cita.objects.filter(vehiculo=cita.vehiculo)
        .exclude(pk=cita.pk)
        .order_by("-fecha", "-hora")[:10]
    )
    return render(
        request,
        "gestion/cita.html",
        {"seccion": "citas", "cita": cita, "historial": historial, "volver": _al_dia(cita)},
    )


@requiere_permiso(VER, CAMBIAR)
def posponer(request, pk):
    cita = _cita(pk)
    if not cita.es_activa:
        messages.error(request, "Esta cita ya no está activa: no se puede posponer.")
        return redirect("gestion:cita", pk=cita.pk)
    form = PosponerForm(request.POST or None, cita=cita, initial={"nota": cita.nota_taller})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            enviado = posponer_cita(cita, d["fecha"], d["hora"], d["nota"])
        except VehiculoYaAgendado as e:
            cita.refresh_from_db()
            form.add_error("fecha", f"Este vehículo ya tiene otra cita ese día ({e.otra.hora_texto}). Elige otro día.")
        except HoraOcupada as e:
            cita.refresh_from_db()
            form.add_error("hora", str(e))
        else:
            messages.success(request, f"La cita quedó pospuesta para el {d['fecha']:%d/%m/%Y} a las {formato_hora(d['hora'])}.")
            _avisar_correo(request, enviado)
            return redirect("gestion:cita", pk=cita.pk)
    return render(request, "gestion/cita_posponer.html", {"seccion": "citas", "cita": cita, "form": form})


@requiere_permiso(VER, CAMBIAR)
@require_GET
def franjas(request, pk):
    """Horas libres para mover esta cita (la propia cita no cuenta contra el cupo)."""
    cita = _cita(pk)
    try:
        fecha = date.fromisoformat(request.GET.get("fecha", ""))
    except ValueError:
        return JsonResponse({"franjas": [], "mensaje": "Fecha no válida."}, status=400)
    horas = franjas_para_personal(fecha, cita.duracion_min, cita.pk)
    return JsonResponse({
        "franjas": [{"valor": h.strftime("%H:%M"), "texto": formato_hora(h)} for h in horas],
        "mensaje": "" if horas else "Ese día no hay horas disponibles (cerrado, sin cupo o ya pasó).",
    })


def _accion(request, pk, funcion, exito, con_correo=True, **kwargs):
    cita = _cita(pk)
    try:
        enviado = funcion(cita, **kwargs)
    except CitaNoModificable as e:
        messages.error(request, str(e))
    else:
        messages.success(request, exito)
        if con_correo:
            _avisar_correo(request, enviado)
    return redirect("gestion:cita", pk=cita.pk)


@requiere_permiso(VER, CAMBIAR)
@require_POST
def confirmar(request, pk):
    return _accion(request, pk, confirmar_cita, "La cita quedó confirmada.")


@requiere_permiso(VER, CAMBIAR)
@require_POST
def completar(request, pk):
    return _accion(request, pk, completar_cita, "La cita quedó como completada.", con_correo=False)


@requiere_permiso(VER, CAMBIAR)
@require_POST
def cancelar(request, pk):
    motivo = request.POST.get("motivo", "").strip()[:500]
    return _accion(request, pk, cancelar_cita_taller, "La cita quedó cancelada.", motivo=motivo)
