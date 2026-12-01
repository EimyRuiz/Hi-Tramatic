"""Reglas de negocio de la tienda. Todo cambio de estado de un pedido pasa por aquí.

Estados y transiciones:

    pendiente ──(confirmar_pago)──> pagado ──> preparando ──> listo / enviado ──> entregado
        │  ▲
        │  └─ rechazar_pago (vuelve a correr el plazo)
        └──(cancelar_pedido / vencimiento)──> cancelado   (el stock vuelve)

El stock se descuenta al CREAR el pedido (queda reservado) y vuelve si se cancela.
Un pedido pagado nunca vence ni se cancela solo.
"""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import inventario
from .models import MovimientoInventario, Pedido, PedidoItem, Producto


class SinStock(Exception):
    """Algún producto ya no tiene las unidades pedidas."""

    def __init__(self, nombres):
        self.nombres = nombres
        super().__init__(", ".join(nombres))


class CambioNoPermitido(Exception):
    """El pedido no está en un estado que permita ese cambio."""


def plazo_de_pago(canal):
    if canal == Pedido.Canal.WHATSAPP:
        return timedelta(hours=settings.PEDIDO_HORAS_WHATSAPP)
    return timedelta(minutes=settings.PEDIDO_MINUTOS_PAGO)


@transaction.atomic
def recordar_datos_entrega(pedido):
    """Guarda en el perfil del cliente el celular y, si es a domicilio, la dirección del pedido,
    para llenar solos sus próximos pedidos (y que el taller los vea en la ficha del cliente)."""
    cliente = pedido.cliente
    cambios = {"telefono": pedido.telefono}
    if pedido.entrega == Pedido.Entrega.DOMICILIO:
        cambios.update(direccion=pedido.direccion, ciudad=pedido.ciudad)
    cambios = {k: v for k, v in cambios.items() if v and getattr(cliente, k) != v}
    for campo, valor in cambios.items():
        setattr(cliente, campo, valor)
    if cambios:
        cliente.save(update_fields=list(cambios))
    return cambios


def crear_pedido(cliente, carrito, canal=Pedido.Canal.WEB, **datos):
    """Crea el pedido en «pendiente de pago», reserva el stock y vacía el carrito.

    Bloquea las filas de los productos (en PostgreSQL) para que dos compras
    simultáneas no vendan la misma última unidad.
    """
    cantidades = {int(k): v for k, v in carrito.datos.items()}
    if not cantidades:
        raise ValueError("El carrito está vacío.")
    productos = Producto.objects.select_for_update().visibles().in_bulk(list(cantidades))

    faltantes = []
    for pk, cantidad in cantidades.items():
        producto = productos.get(pk)
        if producto is None:
            faltantes.append("Un producto que ya no está disponible")
        elif not producto.se_vende_en_linea or producto.stock < cantidad:
            faltantes.append(producto.nombre)
    if faltantes:
        raise SinStock(faltantes)

    datos.setdefault("telefono", getattr(cliente, "telefono", ""))
    pedido = Pedido.objects.create(
        cliente=cliente, canal=canal, vence_en=timezone.now() + plazo_de_pago(canal), **datos
    )
    subtotal = iva = 0
    for pk, cantidad in cantidades.items():
        p = productos[pk]
        iva_unitario = p.iva
        PedidoItem.objects.create(
            pedido=pedido,
            producto=p,
            nombre=p.nombre,
            referencia=p.referencia,
            precio_base_unitario=p.precio_base,
            iva_porcentaje=p.iva_porcentaje,
            iva_unitario=iva_unitario,
            precio_unitario=p.precio_base + iva_unitario,
            cantidad=cantidad,
        )
        inventario.mover(pk, -cantidad, MovimientoInventario.Motivo.VENTA, pedido=pedido)
        subtotal += p.precio_base * cantidad
        iva += iva_unitario * cantidad
    pedido.subtotal, pedido.iva, pedido.total = subtotal, iva, subtotal + iva
    pedido.save(update_fields=["subtotal", "iva", "total"])
    carrito.vaciar()
    return pedido


def _bloquear(pedido):
    return Pedido.objects.select_for_update().get(pk=pedido.pk)


@transaction.atomic
def reportar_pago(pedido):
    """El cliente pulsó «Ya pagué»: el pedido deja de vencer hasta que el taller revise."""
    pedido = _bloquear(pedido)
    if not pedido.puede_reportar_pago:
        raise CambioNoPermitido("Este pedido ya no está esperando el pago.")
    pedido.pago_reportado_en = timezone.now()
    pedido.save(update_fields=["pago_reportado_en", "actualizado"])
    return pedido


@transaction.atomic
def confirmar_pago(pedido):
    """Único punto donde un pedido pasa a «pagado» (hoy lo usa el personal; luego, la pasarela)."""
    pedido = _bloquear(pedido)
    if pedido.estado != Pedido.Estado.PENDIENTE:
        raise CambioNoPermitido("Solo se confirma el pago de un pedido pendiente.")
    pedido.estado = Pedido.Estado.PAGADO
    pedido.pagado_en = timezone.now()
    pedido.vence_en = None
    pedido.save(update_fields=["estado", "pagado_en", "vence_en", "actualizado"])
    return pedido


@transaction.atomic
def rechazar_pago(pedido, motivo=""):
    """El pago reportado no llegó: el pedido vuelve a esperar el pago con un plazo nuevo."""
    pedido = _bloquear(pedido)
    if not pedido.pago_en_revision:
        raise CambioNoPermitido("Este pedido no tiene un pago por revisar.")
    pedido.pago_reportado_en = None
    pedido.vence_en = timezone.now() + plazo_de_pago(pedido.canal)
    if motivo:
        pedido.nota_taller = motivo
    pedido.save(update_fields=["pago_reportado_en", "vence_en", "nota_taller", "actualizado"])
    return pedido


@transaction.atomic
def cancelar_pedido(pedido, vencido=False):
    """Cancela y devuelve el stock. Un pedido ya pagado no se cancela por vencimiento."""
    pedido = _bloquear(pedido)
    if pedido.estado == Pedido.Estado.CANCELADO:
        return pedido
    if vencido and pedido.estado != Pedido.Estado.PENDIENTE:
        raise CambioNoPermitido("Un pedido pagado no vence.")
    if pedido.estado in (Pedido.Estado.ENVIADO, Pedido.Estado.ENTREGADO):
        raise CambioNoPermitido("Un pedido enviado o entregado no se puede cancelar.")
    for item in pedido.items.all():
        if item.producto_id:
            inventario.mover(
                item.producto_id, item.cantidad, MovimientoInventario.Motivo.CANCELACION, pedido=pedido,
                nota="Venció sin pago" if vencido else "",
            )
    pedido.estado = Pedido.Estado.CANCELADO
    pedido.vencido = vencido
    pedido.vence_en = None
    pedido.save(update_fields=["estado", "vencido", "vence_en", "actualizado"])
    return pedido


# Estados a los que el personal mueve un pedido ya pagado, en orden.
SIGUIENTES = {
    Pedido.Estado.PAGADO: [Pedido.Estado.PREPARANDO, Pedido.Estado.LISTO, Pedido.Estado.ENVIADO],
    Pedido.Estado.PREPARANDO: [Pedido.Estado.LISTO, Pedido.Estado.ENVIADO],
    Pedido.Estado.LISTO: [Pedido.Estado.ENTREGADO],
    Pedido.Estado.ENVIADO: [Pedido.Estado.ENTREGADO],
}


def cambiar_estado(pedido, nuevo, guia="", transportadora=""):
    """Cambio de estado hecho por el personal. Valida la transición y usa los servicios de arriba."""
    # Se decide con el estado guardado, no con el del objeto en memoria (puede estar viejo).
    actual = Pedido.objects.values_list("estado", flat=True).get(pk=pedido.pk)
    if nuevo == actual:
        return pedido
    if nuevo == Pedido.Estado.PAGADO:
        return confirmar_pago(pedido)
    if nuevo == Pedido.Estado.CANCELADO:
        return cancelar_pedido(pedido)
    if nuevo not in SIGUIENTES.get(actual, []):
        raise CambioNoPermitido(
            f"No se puede pasar de «{Pedido.Estado(actual).label}» a «{Pedido.Estado(nuevo).label}»."
        )
    if nuevo == Pedido.Estado.ENVIADO and not (guia or pedido.guia):
        raise CambioNoPermitido("Para marcarlo como enviado escribe el número de guía.")
    with transaction.atomic():
        pedido = _bloquear(pedido)
        pedido.estado = nuevo
        if guia:
            pedido.guia = guia
        if transportadora:
            pedido.transportadora = transportadora
        pedido.save()
    return pedido
