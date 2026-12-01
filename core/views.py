from django.shortcuts import render

from . import contenido


def inicio(request):
    # Algunos productos de la tienda (primero los destacados) para la sección «Repuestos».
    from tienda.models import Producto

    productos = Producto.objects.visibles().select_related("categoria").filter(stock__gt=0)[:4]
    return render(
        request,
        "core/inicio.html",
        {"servicios": contenido.servicios(), "proceso": contenido.PROCESO, "productos": productos},
    )


def servicios(request):
    return render(
        request,
        "core/servicios.html",
        {"servicios": contenido.servicios(), "proceso": contenido.PROCESO},
    )


def nosotros(request):
    return render(request, "core/nosotros.html")


def contacto(request):
    # Fila del horario que corresponde a hoy (el horario va: lunes a viernes, sábados, domingos).
    from django.utils import timezone

    dia = timezone.localdate().weekday()
    return render(request, "core/contacto.html", {"hoy_fila": 0 if dia < 5 else dia - 4})


def privacidad(request):
    return render(request, "core/privacidad.html")
