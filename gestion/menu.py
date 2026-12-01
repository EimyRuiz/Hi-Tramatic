"""Secciones del panel. Cada una se muestra en el menú solo si el usuario tiene su permiso,
y la vista de cada sección exige ese mismo permiso (ver views.py)."""
from django.urls import reverse

from .permisos import tiene_permiso

SECCIONES = [
    # (clave, título, nombre de la URL, permiso para verla)
    ("resumen", "Resumen", "gestion:inicio", None),
    ("citas", "Citas", "gestion:citas", "citas.view_cita"),
    ("productos", "Productos", "gestion:productos", "tienda.view_producto"),
    ("pedidos", "Pedidos y ventas", "gestion:pedidos", "tienda.view_pedido"),
    ("usuarios", "Usuarios", "gestion:usuarios", "gestion.gestionar_usuarios"),
]

PERMISO = {clave: permiso for clave, _, _, permiso in SECCIONES}


def menu_para(usuario):
    return [
        {"clave": clave, "titulo": titulo, "url": reverse(url)}
        for clave, titulo, url, permiso in SECCIONES
        if tiene_permiso(usuario, *([permiso] if permiso else []))
    ]
