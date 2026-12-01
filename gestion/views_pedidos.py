"""Pedidos, ventas y comprobantes en el panel.

- Ver pedidos: tienda.view_pedido. Cambiar algo: tienda.change_pedido (el Supervisor no lo tiene).
- Ventas: gestion.ver_ventas.
- Comprobante PDF: verlo en el navegador pide gestion.ver_comprobante; descargarlo pide
  gestion.generar_comprobante (Administradora y Superadmin). Solo existe si el pedido está pagado.
Todos los cambios de estado pasan por tienda/services.py y avisan al cliente por correo.
"""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from tienda import comprobante, whatsapp
from tienda.emails import enviar_cambio_estado
from tienda.models import MovimientoInventario, Pedido
from tienda.services import SIGUIENTES, CambioNoPermitido, cambiar_estado, cancelar_pedido, confirmar_pago, rechazar_pago

from . import ventas as v
from .permisos import requiere_permiso, tiene_permiso

VER, CAMBIAR = "tienda.view_pedido", "tienda.change_pedido"
POR_PAGINA = 30
FILTROS_ESTADO = [("revision", "Pago en revisión"), *Pedido.Estado.choices]


@requiere_permiso(VER)
def lista(request):
    qs = Pedido.objects.select_related("cliente").order_by("-creado")
    f = {k: request.GET.get(k, "").strip() for k in ("q", "estado", "canal", "desde", "hasta")}
    if f["q"]:
        termino = f["q"].lstrip("#")
        filtro = (
            Q(cliente__email__icontains=termino) | Q(cliente__first_name__icontains=termino)
            | Q(cliente__last_name__icontains=termino) | Q(telefono__icontains=termino) | Q(guia__icontains=termino)
        )
        if termino.isdigit():
            filtro |= Q(pk=int(termino))
        qs = qs.filter(filtro)
    if f["estado"] == "revision":
        qs = qs.filter(estado=Pedido.Estado.PENDIENTE, pago_reportado_en__isnull=False)
    elif f["estado"] in Pedido.Estado.values:
        qs = qs.filter(estado=f["estado"])
    if f["canal"] in Pedido.Canal.values:
        qs = qs.filter(canal=f["canal"])
    desde, hasta = v.leer_fecha(f["desde"]), v.leer_fecha(f["hasta"])
    if desde:
        qs = qs.filter(creado__date__gte=desde)
    if hasta:
        qs = qs.filter(creado__date__lte=hasta)

    sumas = qs.exclude(estado=Pedido.Estado.CANCELADO).aggregate(total=Sum("total"))
    pagina = Paginator(qs, POR_PAGINA).get_page(request.GET.get("pagina"))
    return render(request, "gestion/pedidos.html", {
        "seccion": "pedidos", "tab": "pedidos", "pagina": pagina, "f": f,
        "filtros_url": "&".join(f"{k}={val}" for k, val in f.items() if val),
        "estados": FILTROS_ESTADO, "canales": Pedido.Canal.choices,
        "total_filtrado": sumas["total"] or 0,
    })


@requiere_permiso(VER)
def detalle(request, pk):
    pedido = get_object_or_404(Pedido.objects.select_related("cliente").prefetch_related("items"), pk=pk)
    siguientes = [(e, Pedido.Estado(e).label) for e in SIGUIENTES.get(pedido.estado, [])]
    return render(request, "gestion/pedido.html", {
        "seccion": "pedidos", "tab": "pedidos", "pedido": pedido, "siguientes": siguientes,
        "puede_cancelar": pedido.estado not in (Pedido.Estado.CANCELADO, Pedido.Estado.ENVIADO, Pedido.Estado.ENTREGADO),
        "movimientos": pedido_movimientos(pedido),
        "enlace_cliente": whatsapp.enlace_consulta(pedido),
    })


def pedido_movimientos(pedido):
    return MovimientoInventario.objects.filter(pedido=pedido).select_related("producto").order_by("creado")


def _hacer(request, pk, funcion, exito, **kwargs):
    pedido = get_object_or_404(Pedido, pk=pk)
    try:
        pedido = funcion(pedido, **kwargs)
    except CambioNoPermitido as e:
        messages.error(request, str(e))
    else:
        messages.success(request, exito)
        if enviar_cambio_estado(pedido):
            messages.info(request, "Se avisó al cliente por correo.")
        else:
            messages.warning(request, "No se pudo enviar el correo. Avísale al cliente por WhatsApp.")
    return redirect("gestion:pedido", pk=pk)


def _texto(request, campo, largo=500):
    return request.POST.get(campo, "").strip()[:largo]


@requiere_permiso(VER, CAMBIAR)
@require_POST
def confirmar(request, pk):
    return _hacer(request, pk, confirmar_pago, "Pago confirmado: el pedido quedó como pagado.")


@requiere_permiso(VER, CAMBIAR)
@require_POST
def rechazar(request, pk):
    motivo = _texto(request, "motivo") or "No encontramos tu pago. Revisa los datos e inténtalo de nuevo."
    return _hacer(request, pk, rechazar_pago, "Pago rechazado: el pedido vuelve a esperar el pago.", motivo=motivo)


@requiere_permiso(VER, CAMBIAR)
@require_POST
def estado(request, pk):
    nuevo = request.POST.get("estado", "")
    if nuevo not in Pedido.Estado.values or nuevo in (Pedido.Estado.PAGADO, Pedido.Estado.CANCELADO):
        messages.error(request, "Elige un estado válido.")
        return redirect("gestion:pedido", pk=pk)
    return _hacer(
        request, pk, cambiar_estado, f"El pedido pasó a «{Pedido.Estado(nuevo).label}».",
        nuevo=nuevo, guia=_texto(request, "guia", 60), transportadora=_texto(request, "transportadora", 60),
    )


@requiere_permiso(VER, CAMBIAR)
@require_POST
def cancelar(request, pk):
    def cancelar_con_motivo(pedido, motivo):
        pedido = cancelar_pedido(pedido)
        if motivo:
            pedido.nota_taller = motivo
            pedido.save(update_fields=["nota_taller", "actualizado"])
        return pedido

    return _hacer(request, pk, cancelar_con_motivo, "Pedido cancelado. Sus unidades volvieron al inventario.",
                  motivo=_texto(request, "motivo"))


@requiere_permiso(VER, CAMBIAR)
@require_POST
def envio(request, pk):
    """Guardar guía, transportadora o nota sin cambiar de estado (por ejemplo, corregir la guía)."""
    pedido = get_object_or_404(Pedido, pk=pk)
    pedido.guia = _texto(request, "guia", 60)
    pedido.transportadora = _texto(request, "transportadora", 60) or "TCC"
    pedido.nota_taller = _texto(request, "nota_taller")
    pedido.save(update_fields=["guia", "transportadora", "nota_taller", "actualizado"])
    messages.success(request, "Datos de envío guardados. (No se envió correo: el estado no cambió.)")
    return redirect("gestion:pedido", pk=pk)


# ---------------------------------------------------------------- comprobante
@requiere_permiso(VER, "gestion.ver_comprobante")
def comprobante_pdf(request, pk):
    descargar = request.GET.get("descargar") == "1"
    if descargar and not tiene_permiso(request.user, "gestion.generar_comprobante"):
        raise PermissionDenied  # el Supervisor solo lo ve
    return comprobante.respuesta(get_object_or_404(Pedido.objects.select_related("cliente"), pk=pk), descargar)


# --------------------------------------------------------------------- ventas
@requiere_permiso("gestion.ver_ventas")
def ventas(request):
    hoy = timezone.localdate()
    periodo = request.GET.get("periodo", "mes")
    if periodo not in dict(v.PERIODOS):
        periodo = "mes"
    desde, hasta = v.rango(periodo, hoy, v.leer_fecha(request.GET.get("desde")), v.leer_fecha(request.GET.get("hasta")))
    return render(request, "gestion/ventas.html", {
        "seccion": "pedidos", "tab": "ventas", "periodo": periodo, "periodos": v.PERIODOS,
        "r": v.resumen(desde, hasta),
    })
