"""Vencimiento de pedidos sin pagar.

- Web («Pagar»): vence a los settings.PEDIDO_MINUTOS_PAGO minutos.
- WhatsApp: vence a las settings.PEDIDO_HORAS_WHATSAPP horas.
- «Ya pagué» detiene el vencimiento hasta que el personal confirme o rechace el pago.
- Un pedido pagado nunca vence.

Al vencer: se cancela, el stock vuelve y los productos regresan al carrito del cliente.
El carrito vive en la sesión del navegador, así que el comando de cron solo cancela
y marca el pedido; los productos se devuelven al carrito la próxima vez que el cliente
abre la tienda o su cuenta (ver middleware.py).
"""
from django.utils import timezone

from .carrito import Carrito
from .models import Pedido
from .services import CambioNoPermitido, cancelar_pedido


def vencidos(cliente=None):
    qs = Pedido.objects.filter(
        estado=Pedido.Estado.PENDIENTE,
        pago_reportado_en__isnull=True,
        vence_en__isnull=False,
        vence_en__lte=timezone.now(),
    )
    return qs.filter(cliente=cliente) if cliente is not None else qs


def cancelar_vencidos(cliente=None):
    """Cancela los pedidos vencidos (de un cliente o de todos). Devuelve cuántos canceló."""
    n = 0
    for pedido in vencidos(cliente):
        try:
            cancelar_pedido(pedido, vencido=True)
            n += 1
        except CambioNoPermitido:
            # Lo pagaron justo antes de cancelarlo: se respeta el pago.
            continue
    return n


def atender_vencidos(request):
    """Para el cliente con sesión: cancela sus vencidos y devuelve esos productos al carrito.

    Devuelve los pedidos cuyos productos volvieron al carrito (para avisarle).
    """
    cliente = request.user
    cancelar_vencidos(cliente)
    pendientes = list(
        Pedido.objects.filter(
            cliente=cliente, estado=Pedido.Estado.CANCELADO, vencido=True, devuelto_al_carrito=False
        ).prefetch_related("items__producto")
    )
    if not pendientes:
        return []
    carrito = Carrito(request)
    for pedido in pendientes:
        for item in pedido.items.all():
            if item.producto is not None:
                carrito.agregar(item.producto, item.cantidad)
        # update() con filtro: si dos pestañas llegan a la vez, solo una lo devuelve.
    Pedido.objects.filter(pk__in=[p.pk for p in pendientes], devuelto_al_carrito=False).update(
        devuelto_al_carrito=True
    )
    return pendientes
