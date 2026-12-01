"""Único lugar donde cambia el stock. Cada cambio deja un MovimientoInventario.

Los cambios suman o restan sobre el valor guardado (F("stock") ± n) dentro de una
transacción con la fila bloqueada, así nunca se pisan dos cambios simultáneos
(una venta en la web mientras alguien ajusta el inventario en el panel).
"""
from django.db import transaction
from django.db.models import F

from .models import MovimientoInventario, Producto


class StockInsuficiente(Exception):
    pass


@transaction.atomic
def mover(producto_id, cantidad, motivo, *, pedido=None, usuario=None, nota=""):
    """Suma (cantidad > 0) o resta (cantidad < 0) unidades y registra el movimiento."""
    actual = Producto.objects.select_for_update().values_list("stock", flat=True).get(pk=producto_id)
    if actual + cantidad < 0:
        raise StockInsuficiente(f"Solo hay {actual} unidades.")
    Producto.objects.filter(pk=producto_id).update(stock=F("stock") + cantidad)
    return MovimientoInventario.objects.create(
        producto_id=producto_id,
        cantidad=cantidad,
        stock_resultante=actual + cantidad,
        motivo=motivo,
        pedido=pedido,
        usuario=usuario,
        nota=nota[:200],
    )


def ajustar(producto, tipo, cantidad, usuario, nota=""):
    """Ajuste del personal: tipo «entrada» suma, «salida» resta."""
    if cantidad <= 0:
        raise ValueError("La cantidad debe ser mayor que cero.")
    signo = 1 if tipo == MovimientoInventario.Motivo.ENTRADA else -1
    return mover(producto.pk, signo * cantidad, tipo, usuario=usuario, nota=nota)


def registrar_inicial(producto, usuario=None):
    """Al crear un producto con stock, su primer movimiento."""
    if producto.stock:
        MovimientoInventario.objects.create(
            producto=producto, cantidad=producto.stock, stock_resultante=producto.stock,
            motivo=MovimientoInventario.Motivo.INICIAL, usuario=usuario,
        )
