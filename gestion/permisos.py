"""Control de acceso del panel de gestión.

Regla: solo entra el personal (is_staff) con el permiso que pide cada pantalla.
- Sin sesión: va a ingresar.
- Cliente o personal sin el permiso: 403.
- Las acciones que guardan algo piden permisos de cambio (change_/add_), que el
  Supervisor no tiene: así «solo ver» se cumple en el servidor, no solo ocultando botones.
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

ACCESO = "gestion.acceder"


def tiene_permiso(usuario, *permisos):
    return (
        usuario.is_authenticated
        and usuario.is_active
        and usuario.is_staff
        and usuario.has_perms((ACCESO, *permisos))
    )


def requiere_permiso(*permisos):
    """@requiere_permiso("tienda.change_pedido") — siempre exige además entrar al panel."""

    def decorador(vista):
        @wraps(vista)
        @login_required
        def envuelta(request, *args, **kwargs):
            if not tiene_permiso(request.user, *permisos):
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        return envuelta

    return decorador


def es_personal(usuario):
    """Personal con acceso al panel (Superadmin, Administradora o Supervisor)."""
    return tiene_permiso(usuario)


AVISO_PERSONAL = ("Estás con una cuenta del personal: las citas, el carrito y los pedidos son para los clientes. "
                  "Para probarlos, usa una cuenta de cliente.")


def solo_clientes(vista):
    """Las pantallas del cliente (agendar, carrito, comprar, Mi cuenta) no son para el personal:
    se le devuelve a su panel. Si la petición viene por fetch, responde JSON con el aviso."""

    @wraps(vista)
    def envuelta(request, *args, **kwargs):
        if es_personal(request.user):
            from django.contrib import messages
            from django.http import JsonResponse
            from django.shortcuts import redirect

            if request.headers.get("X-Requested-With") == "fetch":
                return JsonResponse({"ok": False, "mensaje": AVISO_PERSONAL, "unidades": 0}, status=403)
            messages.info(request, AVISO_PERSONAL)
            return redirect("gestion:inicio")
        return vista(request, *args, **kwargs)

    return envuelta
