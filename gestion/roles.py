"""Roles del personal, como grupos de Django con permisos fijos.

- Superadmin: es un superusuario (`createsuperuser`); tiene todos los permisos.
- Administradora: citas, productos, pedidos y ventas, comprobantes. No usuarios.
- Supervisor: lo mismo, pero solo ver. No crea, no edita, no borra, no genera comprobantes.

Los grupos se crean y se corrigen solos después de cada `migrate` (ver apps.py),
así que si alguien les cambia permisos a mano en el admin, vuelven a quedar como aquí.
"""
from django.contrib.auth.models import Group, Permission
from django.db.models import Q

ADMINISTRADORA = "Administradora"
SUPERVISOR = "Supervisor"

# "app.codename"
_VER = [
    "gestion.acceder",
    "gestion.ver_ventas",
    "gestion.ver_comprobante",
    "citas.view_cita",
    "citas.view_dianolaborable",
    "cuentas.view_vehiculo",
    "tienda.view_categoria",
    "tienda.view_producto",
    "tienda.view_pedido",
    "tienda.view_pedidoitem",
]

PERMISOS = {
    SUPERVISOR: _VER,
    ADMINISTRADORA: _VER + [
        "gestion.generar_comprobante",
        "citas.add_cita",
        "citas.change_cita",
        "citas.add_dianolaborable",
        "citas.change_dianolaborable",
        "citas.delete_dianolaborable",
        "tienda.add_categoria",
        "tienda.change_categoria",
        "tienda.add_producto",
        "tienda.change_producto",  # desactivar = editar (no se borran productos)
        "tienda.change_pedido",
    ],
}

# Para mostrar y para el comando asignar_rol
NOMBRES = {"administradora": ADMINISTRADORA, "supervisor": SUPERVISOR}


def _permisos(codigos):
    filtro = Q()
    for codigo in codigos:
        app, codename = codigo.split(".")
        filtro |= Q(content_type__app_label=app, codename=codename)
    encontrados = list(Permission.objects.filter(filtro))
    if len(encontrados) != len(codigos):
        faltan = set(codigos) - {f"{p.content_type.app_label}.{p.codename}" for p in encontrados}
        raise RuntimeError(f"Faltan permisos en la base de datos: {sorted(faltan)}")
    return encontrados


def sincronizar_roles():
    """Crea los grupos y les deja exactamente los permisos de PERMISOS."""
    for nombre, codigos in PERMISOS.items():
        grupo, _ = Group.objects.get_or_create(name=nombre)
        grupo.permissions.set(_permisos(codigos))


def rol_de(usuario):
    """Nombre del rol para mostrar, o "" si no es personal."""
    if not usuario.is_authenticated or not usuario.is_staff:
        return ""
    if usuario.is_superuser:
        return "Superadmin"
    nombre = rol_clave(usuario)
    return NOMBRES.get(nombre, "")


def rol_clave(usuario):
    """"administradora", "supervisor" o "ninguno". Usa los grupos precargados si los hay."""
    grupos = {g.name for g in usuario.groups.all()}
    for clave, nombre in NOMBRES.items():
        if nombre in grupos:
            return clave
    return "ninguno"


def asignar_rol(usuario, rol):
    """rol: "administradora", "supervisor" o "ninguno" (vuelve a ser cliente)."""
    usuario.groups.remove(*Group.objects.filter(name__in=PERMISOS))
    if rol == "ninguno":
        if not usuario.is_superuser:
            usuario.is_staff = False
    else:
        usuario.groups.add(Group.objects.get(name=NOMBRES[rol]))
        usuario.is_staff = True
    usuario.save(update_fields=["is_staff"])
    # Django guarda en caché los permisos del objeto: se limpian para que el cambio se vea ya.
    for cache in ("_perm_cache", "_user_perm_cache", "_group_perm_cache"):
        usuario.__dict__.pop(cache, None)
    return usuario
