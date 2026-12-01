"""Ventas por período. Misma definición que el Resumen: pedido con pago confirmado
(pagado_en dentro del período) que no terminó cancelado."""
from datetime import date, datetime, time, timedelta

from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from tienda.models import Pedido, PedidoItem

PERIODOS = [
    ("hoy", "Hoy"),
    ("semana", "Esta semana"),
    ("mes", "Este mes"),
    ("mes_anterior", "Mes anterior"),
    ("anio", "Este año"),
    ("rango", "Fechas…"),
]


def rango(periodo, hoy, desde=None, hasta=None):
    """(desde, hasta) como fechas, ambas incluidas."""
    if periodo == "hoy":
        return hoy, hoy
    if periodo == "semana":
        return hoy - timedelta(days=hoy.weekday()), hoy
    if periodo == "mes_anterior":
        fin = hoy.replace(day=1) - timedelta(days=1)
        return fin.replace(day=1), fin
    if periodo == "anio":
        return hoy.replace(month=1, day=1), hoy
    if periodo == "rango" and desde and hasta:
        return (desde, hasta) if desde <= hasta else (hasta, desde)
    return hoy.replace(day=1), hoy  # mes


def _momento(fecha):
    return timezone.make_aware(datetime.combine(fecha, time.min))


def vendidos(desde, hasta):
    return Pedido.objects.filter(
        pagado_en__gte=_momento(desde), pagado_en__lt=_momento(hasta + timedelta(days=1))
    ).exclude(estado=Pedido.Estado.CANCELADO)


def resumen(desde, hasta):
    qs = vendidos(desde, hasta)
    tot = qs.aggregate(total=Sum("total"), subtotal=Sum("subtotal"), iva=Sum("iva"), pedidos=Count("id"))
    tot = {k: v or 0 for k, v in tot.items()}
    tot["promedio"] = tot["total"] // tot["pedidos"] if tot["pedidos"] else 0

    por_canal = {c: {"nombre": n, "total": 0, "pedidos": 0} for c, n in Pedido.Canal.choices}
    for fila in qs.order_by().values("canal").annotate(total=Sum("total"), pedidos=Count("id")):
        por_canal[fila["canal"]].update(total=fila["total"], pedidos=fila["pedidos"])

    zona = timezone.get_current_timezone()
    por_dia_bd = {
        f["dia"]: f
        for f in qs.annotate(dia=TruncDate("pagado_en", tzinfo=zona))
        .order_by().values("dia").annotate(total=Sum("total"), pedidos=Count("id"))
    }
    dias, d = [], desde
    maximo = max((f["total"] for f in por_dia_bd.values()), default=0)
    if (hasta - desde).days <= 62:  # tabla por día solo para períodos cortos
        while d <= hasta:
            f = por_dia_bd.get(d, {"total": 0, "pedidos": 0})
            dias.append({
                "fecha": d, "total": f["total"], "pedidos": f["pedidos"],
                "barra": round(f["total"] * 100 / maximo) if maximo else 0,
            })
            d += timedelta(days=1)

    productos = (
        PedidoItem.objects.filter(pedido__in=qs)
        .values("nombre", "referencia")
        .annotate(unidades=Sum("cantidad"), total=Sum(F("precio_unitario") * F("cantidad")))
        .order_by("-total", "nombre")[:10]
    )
    return {
        **tot, "desde": desde, "hasta": hasta, "por_canal": list(por_canal.values()),
        "dias": dias, "productos": list(productos),
    }


def leer_fecha(texto):
    try:
        return date.fromisoformat(texto or "")
    except ValueError:
        return None
