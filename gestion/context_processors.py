from .menu import menu_para
from .permisos import tiene_permiso
from .roles import rol_de


def gestion(request):
    """Menú del panel y rol del usuario, solo para el personal."""
    usuario = getattr(request, "user", None)
    if usuario is None or not tiene_permiso(usuario):
        return {"es_personal": False}
    return {"es_personal": True, "menu_gestion": menu_para(usuario), "rol_actual": rol_de(usuario)}
