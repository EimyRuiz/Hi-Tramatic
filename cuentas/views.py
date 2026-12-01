from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from citas.models import ESTADOS_ACTIVOS
from gestion.permisos import es_personal, solo_clientes

from tienda import whatsapp

from .forms import LoginForm, PerfilForm, RegistroForm, VehiculoForm


def es_modal(request):
    """True si el formulario llegó desde el modal (envío con fetch)."""
    return request.headers.get("X-Requested-With") == "fetch"


def respuesta_modal_errores(request, form):
    """Devuelve los campos con sus errores para pintarlos dentro del modal."""
    html = render_to_string("partials/form.html", {"form": form}, request=request)
    return JsonResponse({"ok": False, "html": html}, status=400)


class IngresarView(auth_views.LoginView):
    template_name = "cuentas/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if es_modal(self.request):
            kwargs["auto_id"] = "modal-login-%s"
        return kwargs

    def get_success_url(self):
        """El personal va directo a su panel; los clientes vuelven a la página donde estaban."""
        destino = super().get_success_url()
        if es_personal(self.request.user) and not destino.startswith(("/gestion/", "/admin/")):
            return reverse("gestion:inicio")
        return destino

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        if es_modal(self.request):
            return JsonResponse({"ok": True, "redirect": self.get_success_url()})
        return respuesta

    def form_invalid(self, form):
        if es_modal(self.request):
            return respuesta_modal_errores(self.request, form)
        return super().form_invalid(form)


def registro(request):
    if request.user.is_authenticated:
        if es_modal(request):
            return JsonResponse({"ok": True, "redirect": reverse("cuentas:panel")})
        return redirect("cuentas:panel")

    modal = es_modal(request)
    siguiente = request.POST.get("next") or request.GET.get("next") or ""
    form = RegistroForm(request.POST or None, auto_id="modal-registro-%s" if modal else "id_%s")
    if request.method == "POST":
        if form.is_valid():
            usuario = form.save()
            login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "¡Bienvenido a HI-TRAMATIC! Tu cuenta quedó creada.")
            destino = reverse("cuentas:panel")
            if url_has_allowed_host_and_scheme(
                siguiente, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                destino = siguiente
            if modal:
                return JsonResponse({"ok": True, "redirect": destino})
            return redirect(destino)
        if modal:
            return respuesta_modal_errores(request, form)
    return render(request, "cuentas/registro.html", {"form": form, "next": siguiente})


@solo_clientes
@login_required
def panel(request):
    hoy = timezone.localdate()
    citas = request.user.citas.select_related("vehiculo")
    proximas = citas.filter(estado__in=ESTADOS_ACTIVOS, fecha__gte=hoy).order_by("fecha", "hora")
    historial = citas.exclude(pk__in=proximas.values("pk")).order_by("-fecha", "-hora")[:20]
    return render(
        request,
        "cuentas/panel_inicio.html",
        {"seccion": "citas", "proximas": proximas, "historial": historial},
    )


@solo_clientes
@login_required
def perfil(request):
    form = PerfilForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Tus datos se actualizaron.")
        return redirect("cuentas:perfil")
    return render(request, "cuentas/perfil.html", {"seccion": "perfil", "form": form})


@solo_clientes
@login_required
def vehiculos(request):
    lista = request.user.vehiculos.annotate(n_citas=Count("citas"))
    return render(request, "cuentas/vehiculos.html", {"seccion": "vehiculos", "vehiculos": lista})


@solo_clientes
@login_required
def vehiculo_form(request, pk=None):
    """Agregar (sin pk) o editar un vehículo del cliente."""
    vehiculo = get_object_or_404(request.user.vehiculos, pk=pk) if pk else None
    form = VehiculoForm(request.POST or None, instance=vehiculo, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Vehículo guardado." if vehiculo else "Vehículo agregado.")
        return redirect("cuentas:vehiculos")
    return render(
        request,
        "cuentas/vehiculo_form.html",
        {"seccion": "vehiculos", "form": form, "vehiculo": vehiculo},
    )


@solo_clientes
@login_required
@require_POST
def vehiculo_borrar(request, pk):
    vehiculo = get_object_or_404(request.user.vehiculos, pk=pk)
    if vehiculo.citas.exists():
        messages.error(request, "Este vehículo tiene citas en tu historial, por eso no se puede borrar.")
    else:
        vehiculo.delete()
        messages.success(request, "Vehículo borrado.")
    return redirect("cuentas:vehiculos")


@solo_clientes
@login_required
def pedidos(request):
    lista = list(request.user.pedidos.prefetch_related("items"))
    return render(request, "cuentas/pedidos.html", {"seccion": "pedidos", "pedidos": lista})


@solo_clientes
@login_required
def pedido(request, pk):
    pedido = get_object_or_404(request.user.pedidos.prefetch_related("items"), pk=pk)
    return render(request, "cuentas/pedido.html", {"seccion": "pedidos", "pedido": pedido})


@solo_clientes
@login_required
def preguntar_pedido(request):
    """Botón general «Preguntar por el estado de mi pedido»: elegir el pedido (o ir directo si hay uno)."""
    lista = list(request.user.pedidos.prefetch_related("items"))
    if len(lista) == 1:
        return redirect("cuentas:pedido_whatsapp", pk=lista[0].pk)
    return render(request, "cuentas/preguntar_pedido.html", {"seccion": "pedidos", "pedidos": lista})


@solo_clientes
@login_required
def pedido_whatsapp(request, pk):
    """Abre WhatsApp con el número, el estado y el total de ESE pedido (solo los propios)."""
    pedido = get_object_or_404(request.user.pedidos.prefetch_related("items"), pk=pk)
    return redirect(whatsapp.enlace_consulta(pedido))


@solo_clientes
@login_required
def pedido_comprobante(request, pk):
    """Comprobante de venta en PDF de un pedido propio y pagado (si no, 404)."""
    from tienda import comprobante

    pedido = get_object_or_404(request.user.pedidos.prefetch_related("items"), pk=pk)
    return comprobante.respuesta(pedido, descargar=True)
