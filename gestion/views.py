from django.shortcuts import render
from django.utils import timezone

from . import resumen
from .menu import PERMISO
from .permisos import requiere_permiso, tiene_permiso


def _pantalla(request, seccion, plantilla, contexto=None):
    return render(request, plantilla, {"seccion": seccion, **(contexto or {})})


@requiere_permiso()
def inicio(request):
    """Resumen: cada bloque aparece solo si el rol tiene permiso de ver esos datos."""
    hoy = timezone.localdate()
    u = request.user
    contexto = {"hoy": hoy}
    if tiene_permiso(u, PERMISO["citas"]):
        contexto["citas_hoy"] = list(resumen.citas_hoy(hoy))
        contexto["semana"] = resumen.citas_semana(hoy)
    if tiene_permiso(u, PERMISO["pedidos"]):
        contexto["pedidos"] = resumen.pedidos_por_atender()
    if tiene_permiso(u, "gestion.ver_ventas"):
        contexto["ventas"] = resumen.ventas_mes(hoy)
    if tiene_permiso(u, PERMISO["productos"]):
        contexto["stock"] = resumen.stock_bajo()
    return _pantalla(request, "resumen", "gestion/inicio.html", contexto)

