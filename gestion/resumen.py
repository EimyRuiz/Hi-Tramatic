"""Cifras del Resumen del panel. Cada función recibe la fecha de hoy para poder probarla.

Definiciones:
- Venta: pedido con pago confirmado (pagado_en) que no terminó cancelado.
  Se cuenta en el mes en que se confirmó el pago, no en el que se hizo el pedido.
- Pedidos por atender: pendientes con pago reportado («Ya pagué»), pagados sin preparar,
  y en preparación. Los pendientes sin pago reportado solo se cuentan aparte.
- Stock bajo: productos visibles, con precio, con stock <= su alerta (stock_minimo).
"""
from datetime import datetime, time, timedelta

from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from citas.models import ESTADOS_ACTIVOS, Cita
from tienda.models import Pedido, Producto

DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _inicio_dia(fecha):
    return timezone.make_aware(datetime.combine(fecha, time.min))


def _mes(fecha):
    primero = fecha.replace(day=1)
    siguiente = (primero + timedelta(days=32)).replace(day=1)
    return primero, siguiente


def citas_hoy(hoy):
    return (
        Cita.objects.filter(fecha=hoy, estado__in=ESTADOS_ACTIVOS)
        .select_related("cliente", "vehiculo")
        .order_by("hora")
    )


def citas_semana(hoy):
    """Lunes a domingo de la semana de hoy, con el número de citas activas de cada día."""
    lunes = hoy - timedelta(days=hoy.weekday())
    domingo = lunes + timedelta(days=6)
    conteo = dict(
        Cita.objects.filter(fecha__range=(lunes, domingo), estado__in=ESTADOS_ACTIVOS)
        .order_by()
        .values_list("fecha")
        .annotate(n=Count("id"))
    )
    dias = [
        {"fecha": lunes + timedelta(days=i), "nombre": DIAS[i], "n": conteo.get(lunes + timedelta(days=i), 0)}
        for i in range(7)
    ]
    for d in dias:
        d["hoy"] = d["fecha"] == hoy
        d["pasado"] = d["fecha"] < hoy
    return {"dias": dias, "total": sum(d["n"] for d in dias), "desde": lunes, "hasta": domingo}


def pedidos_por_atender():
    por_atender = Q(estado=Pedido.Estado.PENDIENTE, pago_reportado_en__isnull=False) | Q(
        estado__in=[Pedido.Estado.PAGADO, Pedido.Estado.PREPARANDO]
    )
    lista = Pedido.objects.filter(por_atender).select_related("cliente").order_by("creado")
    esperando = Pedido.objects.filter(estado=Pedido.Estado.PENDIENTE, pago_reportado_en__isnull=True).count()
    return {"lista": lista[:10], "total": lista.count(), "esperando_pago": esperando}


def ventas_mes(hoy):
    """Ventas del mes de hoy y comparación con el mismo tramo del mes anterior."""
    desde, hasta = _mes(hoy)
    actual = _ventas(_inicio_dia(desde), _inicio_dia(min(hasta, hoy + timedelta(days=1))))

    anterior_desde = (desde - timedelta(days=1)).replace(day=1)
    # Mismo número de días transcurridos, para comparar parejo (1 al 18 contra 1 al 18).
    dias = (hoy - desde).days + 1
    anterior_hasta = min(anterior_desde + timedelta(days=dias), desde)
    anterior = _ventas(_inicio_dia(anterior_desde), _inicio_dia(anterior_hasta))

    cambio = None
    if anterior["total"]:
        cambio = round((actual["total"] - anterior["total"]) * 100 / anterior["total"])
    return {
        **actual,
        "mes": f"{MESES[hoy.month]} {hoy.year}",
        "anterior": anterior,
        "mes_anterior": MESES[anterior_desde.month],
        "cambio": cambio,
        "cambio_abs": abs(cambio) if cambio is not None else None,
        "promedio": actual["total"] // actual["pedidos"] if actual["pedidos"] else 0,
    }


def _ventas(desde, hasta):
    fila = (
        Pedido.objects.filter(pagado_en__gte=desde, pagado_en__lt=hasta)
        .exclude(estado=Pedido.Estado.CANCELADO)
        .aggregate(total=Sum("total"), subtotal=Sum("subtotal"), iva=Sum("iva"), pedidos=Count("id"))
    )
    return {k: fila[k] or 0 for k in ("total", "subtotal", "iva", "pedidos")}


def stock_bajo():
    qs = (
        Producto.objects.visibles()
        .filter(precio_base__isnull=False, stock__lte=F("stock_minimo"))
        .select_related("categoria")
        .order_by("stock", "nombre")
    )
    return {"lista": qs[:10], "total": qs.count(), "agotados": qs.filter(stock=0).count()}
