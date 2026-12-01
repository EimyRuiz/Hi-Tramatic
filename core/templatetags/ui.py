"""Piezas del diseño que se usan en todas las plantillas (registradas como builtins en settings).

{% icono "calendario" %}            icono de trazo (hereda el color del texto)
{% icono "calendario" "i-l rojo" %} con clases extra (tamaño, color)
{% foto "portada.jpg" "Caja automática sobre el banco" "1800 × 1200" %}
    Si existe static/img/fotos/portada.jpg muestra la foto; si no, un recuadro marcado
    que dice qué foto va ahí. Así basta con dejar el archivo en esa carpeta.
"""
from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

ICONOS = {
    "calendario": '<rect x="4" y="5.5" width="16" height="14.5" rx="2.5"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
    "flecha": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "flecha-izq": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "flecha-diag": '<path d="M7 17 17 7M9 7h8v8"/>',
    "flecha-abajo": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "izq": '<path d="m15 6-6 6 6 6"/>',
    "der": '<path d="m9 6 6 6-6 6"/>',
    "lupa": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "usuario": '<circle cx="12" cy="8" r="4"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/>',
    "usuarios": '<circle cx="9" cy="8.5" r="3.5"/><path d="M3 19.5a6 6 0 0 1 12 0M15.5 5.2a3.5 3.5 0 0 1 0 6.6M17.5 14a6 6 0 0 1 3.5 5.5"/>',
    "whatsapp": '<path d="M12 3.5a8.5 8.5 0 0 0-7.4 12.7L3.5 20.5l4.4-1.1A8.5 8.5 0 1 0 12 3.5Z"/><path d="M9.2 8.6c.2-.4.4-.5.7-.5h.5c.2 0 .4.1.5.4l.6 1.5c.1.2 0 .4-.1.6l-.5.6c.6 1.1 1.5 2 2.6 2.6l.6-.5c.2-.2.4-.2.6-.1l1.5.7c.2.1.3.3.3.5v.5c0 .4-.2.7-.5.8-.9.4-2.1.3-3.8-.9-1.5-1-2.5-2.4-2.9-3.6-.3-.8-.2-1.5 0-1.9Z"/>',
    "carrito": '<path d="M3.5 4.5h2l2.2 10.2a1.6 1.6 0 0 0 1.6 1.3h8.1a1.6 1.6 0 0 0 1.6-1.2L20.5 8H6.4"/><circle cx="9.5" cy="19.5" r="1"/><circle cx="17" cy="19.5" r="1"/>',
    "bolsa": '<path d="M5.5 8h13l-1 12h-11Z"/><path d="M9 8V6.5a3 3 0 0 1 6 0V8"/>',
    "play": '<path d="M9 6.5v11l9-5.5Z" fill="currentColor" stroke="none"/>',
    "escudo": '<path d="M12 3 5 5.8v5.6c0 4.4 2.9 8 7 9.6 4.1-1.6 7-5.2 7-9.6V5.8L12 3Z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    "auto": '<path d="M4.5 16.5V12l2-5.2c.3-.8 1-1.3 1.9-1.3h7.2c.9 0 1.6.5 1.9 1.3l2 5.2v4.5"/><path d="M4.5 12h15M4.5 16.5h15M6.5 16.5v2M17.5 16.5v2"/>',
    "medalla": '<circle cx="12" cy="9" r="5.5"/><path d="m9 13.8-1.5 6.7 4.5-2.2 4.5 2.2-1.5-6.7"/><path d="m12 6.6.8 1.6 1.7.2-1.2 1.2.3 1.7-1.6-.8-1.6.8.3-1.7-1.2-1.2 1.7-.2Z"/>',
    "llave": '<path d="M14.5 6.5a4 4 0 0 0-5.3 5.2L4 17l3 3 5.3-5.2a4 4 0 0 0 5.2-5.3l-2.6 2.6-2.4-.6-.6-2.4Z"/>',
    "engranaje": '<circle cx="12" cy="12" r="3"/><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8"/>',
    "scanner": '<rect x="4" y="4" width="16" height="12" rx="2.5"/><path d="M8 20h8M12 16v4M7.5 11l2-2.5 2 3 2-4 2.5 3.5"/>',
    "chip": '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 3.5V7M14 3.5V7M10 17v3.5M14 17v3.5M3.5 10H7M3.5 14H7M17 10h3.5M17 14h3.5"/>',
    "ubicacion": '<path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11Z"/><circle cx="12" cy="10" r="2.4"/>',
    "reloj": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "correo": '<rect x="3.5" y="5.5" width="17" height="13" rx="2.5"/><path d="m4 7 8 6 8-6"/>',
    "estrella": '<path d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9Z" fill="currentColor" stroke="none"/>',
    "inicio": '<path d="M4 11 12 4l8 7v8.5a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1Z"/>',
    "cuadros": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    "caja": '<path d="M4 7.5 12 3.5l8 4v9L12 20.5l-8-4Z"/><path d="M4 7.5 12 11.5l8-4M12 11.5v9"/>',
    "recibo": '<path d="M6 3.5h12v17l-3-2-3 2-3-2-3 2Z"/><path d="M9 8h6M9 11.5h6M9 15h4"/>',
    "grafica": '<path d="M4 20h16M7 16v-4M11.5 16V8M16 16v-6"/>',
    "salir": '<path d="M14 4.5h4a1.5 1.5 0 0 1 1.5 1.5v12a1.5 1.5 0 0 1-1.5 1.5h-4M10 16l-4-4 4-4M6 12h10"/>',
    "tienda": '<path d="M4.5 9.5V20h15V9.5M3.5 9.5l1.5-5h14l1.5 5"/>',
    "camion": '<path d="M3.5 6.5h10v9h-10zM13.5 9.5h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.7"/><circle cx="17" cy="17.5" r="1.7"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "mas": '<path d="M12 5v14M5 12h14"/>',
    "menos": '<path d="M5 12h14"/>',
    "cerrar": '<path d="M6 6l12 12M18 6 6 18"/>',
    "menu": '<path d="M4 8h16M4 16h16"/>',
    "candado": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 7 0v3"/>',
    "alerta": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5M12 16v.01"/>',
    "copiar": '<rect x="8" y="8" width="11.5" height="11.5" rx="2"/><path d="M5 15.5V6a1.5 1.5 0 0 1 1.5-1.5H16"/>',
    "descargar": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "editar": '<path d="M4 20h4L19 9l-4-4L4 16Z"/>',
    "basura": '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>',
    "camara": '<path d="M4 8.5h3l1.5-2h7l1.5 2h3v10H4z"/><circle cx="12" cy="13" r="3.2"/>',
    "comillas": '<path d="M9.5 7C7 7.8 5.5 9.7 5.5 12.5V17h5v-5h-3c0-1.8.9-3 2.6-3.6ZM18.5 7c-2.5.8-4 2.7-4 5.5V17h5v-5h-3c0-1.8.9-3 2.6-3.6Z"/>',
    "birrete": '<path d="M3 8.5 12 4l9 4.5-9 4.5-9-4.5Zm4 2v4.5c0 1.4 2.2 3 5 3s5-1.6 5-3v-4.5M21 8.5v5"/>',
    "instagram": '<rect x="4" y="4" width="16" height="16" rx="5"/><circle cx="12" cy="12" r="3.5"/>',
    "tiktok": '<path d="M14 4v10.5a3.5 3.5 0 1 1-3.5-3.5M14 4c.4 2.4 2 4 4.5 4.3"/>',
    "facebook": '<path d="M14 8.5h2.5V5H14a3.5 3.5 0 0 0-3.5 3.5V11H8v3.5h2.5V20H14v-5.5h2.5L17 11h-3V9a.5.5 0 0 1 .5-.5Z"/>',
    "prohibido": '<circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/>',
}


@register.simple_tag
def icono(nombre, clases=""):
    trazo = ICONOS.get(nombre, ICONOS["alerta"])
    return format_html('<svg class="i {}" viewBox="0 0 24 24" aria-hidden="true">{}</svg>', clases, mark_safe(trazo))


@register.inclusion_tag("partials/foto.html")
def foto(archivo, que_va, tamano="", clases=""):
    ruta = f"img/fotos/{archivo}"
    return {"url": static(ruta) if finders.find(ruta) else "", "que_va": que_va, "tamano": tamano, "clases": clases}


@register.simple_tag
def estatico(ruta):
    """URL de un archivo estático con su fecha de cambio (?v=...), para que el navegador
    descargue la versión nueva cada vez que cambia el diseño en lugar de usar la vieja de su caché."""
    import os

    archivo = finders.find(ruta)
    version = int(os.path.getmtime(archivo)) if archivo else 0
    return f"{static(ruta)}?v={version}"
