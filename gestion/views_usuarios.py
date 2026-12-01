"""Usuarios en el panel: clientes y personal. Solo el Superadmin (gestion.gestionar_usuarios).

- Lista con búsqueda y filtro (clientes, personal, desactivados).
- Ficha de cada usuario: datos, vehículos, pedidos y citas.
- Asignar rol: Administradora, Supervisor o ninguno (cliente). Usa gestion.roles.asignar_rol,
  lo mismo que el comando `asignar_rol`.
- Desactivar o reactivar la cuenta: una cuenta desactivada no puede ingresar.
Reglas: nadie se cambia el rol ni se desactiva a sí mismo, y no se toca a otro Superadmin
(eso se hace con `createsuperuser` o en el admin de Django).
"""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from citas.models import Cita
from tienda.models import Pedido

from .menu import PERMISO
from .permisos import requiere_permiso
from .roles import NOMBRES, asignar_rol, rol_clave, rol_de

Usuario = get_user_model()
PERMISO_USUARIOS = PERMISO["usuarios"]
POR_PAGINA = 30
TIPOS = [("clientes", "Clientes"), ("personal", "Personal"), ("inactivos", "Desactivados")]
ROLES = [("ninguno", "Cliente (sin acceso al panel)"), ("administradora", NOMBRES["administradora"]),
         ("supervisor", NOMBRES["supervisor"])]
PAGADOS = [e for e in Pedido.Estado.values if e not in (Pedido.Estado.PENDIENTE, Pedido.Estado.CANCELADO)]


def _rol_texto(u):
    if u.is_superuser:
        return "Superadmin"
    if u.is_staff:
        return rol_de(u) or "Personal sin rol"
    return "Cliente"


def _bloqueo(request, usuario):
    """Motivo por el que no se puede cambiar esta cuenta, o "" si se puede."""
    if usuario.pk == request.user.pk:
        return "Es tu propia cuenta: no puedes cambiarte el rol ni desactivarte."
    if usuario.is_superuser:
        return "Es una cuenta Superadmin: se maneja desde el admin de Django."
    return ""


@requiere_permiso(PERMISO_USUARIOS)
def lista(request):
    f = {k: request.GET.get(k, "").strip() for k in ("q", "tipo")}
    qs = Usuario.objects.prefetch_related("groups").annotate(
        num_pedidos=Count("pedidos", distinct=True), num_citas=Count("citas", distinct=True),
    ).order_by("-date_joined")
    if f["q"]:
        t = f["q"]
        qs = qs.filter(Q(email__icontains=t) | Q(first_name__icontains=t) | Q(last_name__icontains=t)
                       | Q(telefono__icontains=t))
    if f["tipo"] == "clientes":
        qs = qs.filter(is_staff=False, is_superuser=False, is_active=True)
    elif f["tipo"] == "personal":
        qs = qs.filter(Q(is_staff=True) | Q(is_superuser=True))
    elif f["tipo"] == "inactivos":
        qs = qs.filter(is_active=False)

    pagina = Paginator(qs, POR_PAGINA).get_page(request.GET.get("pagina"))
    for u in pagina.object_list:
        u.rol_texto = _rol_texto(u)
    cuentas = Usuario.objects.aggregate(
        clientes=Count("pk", filter=Q(is_staff=False, is_superuser=False, is_active=True)),
        personal=Count("pk", filter=Q(is_staff=True) | Q(is_superuser=True)),
        inactivos=Count("pk", filter=Q(is_active=False)),
    )
    return render(request, "gestion/usuarios.html", {
        "seccion": "usuarios", "pagina": pagina, "f": f, "tipos": TIPOS, "cuentas": cuentas,
        "filtros_url": "&".join(f"{k}={v}" for k, v in f.items() if v),
    })


@requiere_permiso(PERMISO_USUARIOS)
def detalle(request, pk):
    usuario = get_object_or_404(Usuario.objects.prefetch_related("groups"), pk=pk)
    pedidos = Pedido.objects.filter(cliente=usuario).order_by("-creado")
    citas = Cita.objects.filter(cliente=usuario).select_related("vehiculo").order_by("-fecha", "-hora")
    return render(request, "gestion/usuario.html", {
        "seccion": "usuarios", "u": usuario, "rol_texto": _rol_texto(usuario),
        "rol_elegido": rol_clave(usuario), "roles": ROLES,
        "bloqueo": _bloqueo(request, usuario),
        "vehiculos": usuario.vehiculos.all(),
        "pedidos": pedidos[:10], "num_pedidos": pedidos.count(),
        "comprado": pedidos.filter(estado__in=PAGADOS).aggregate(t=Sum("total"))["t"] or 0,
        "citas": citas[:10], "num_citas": citas.count(),
    })


@require_POST
@requiere_permiso(PERMISO_USUARIOS)
def cambiar_rol(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    rol = request.POST.get("rol", "")
    motivo = _bloqueo(request, usuario)
    if motivo:
        messages.error(request, motivo)
    elif rol not in dict(ROLES):
        messages.error(request, "Elige un rol válido.")
    elif rol == rol_clave(usuario) and usuario.is_staff == (rol != "ninguno"):
        messages.info(request, f"{usuario.nombre_completo} ya tenía ese rol.")
    else:
        asignar_rol(usuario, rol)
        texto = NOMBRES.get(rol, "cliente, sin acceso al panel")
        messages.success(request, f"Listo: {usuario.nombre_completo} ahora es {texto}.")
        if rol != "ninguno" and not usuario.is_active:
            messages.warning(request, "Ojo: la cuenta está desactivada. Reactívala para que pueda ingresar.")
    return redirect("gestion:usuario", pk=usuario.pk)


@require_POST
@requiere_permiso(PERMISO_USUARIOS)
def cambiar_activo(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    motivo = _bloqueo(request, usuario)
    if motivo:
        messages.error(request, motivo)
    else:
        usuario.is_active = not usuario.is_active
        usuario.save(update_fields=["is_active"])
        if usuario.is_active:
            messages.success(request, f"Cuenta de {usuario.nombre_completo} reactivada: ya puede ingresar.")
        else:
            messages.success(request, f"Cuenta de {usuario.nombre_completo} desactivada: ya no puede ingresar. "
                                      "Sus pedidos y citas se conservan.")
    return redirect("gestion:usuario", pk=usuario.pk)
