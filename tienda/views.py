from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from gestion.permisos import solo_clientes

from . import whatsapp
from .carrito import Carrito
from .emails import enviar_pago_reportado, enviar_pedido_recibido
from .forms import EntregaForm
from .models import Categoria, Pedido, Producto
from .services import CambioNoPermitido, SinStock, crear_pedido, recordar_datos_entrega, reportar_pago

POR_PAGINA = 24


def catalogo(request):
    categorias = Categoria.objects.filter(activa=True).annotate(
        n=Count("productos", filter=Q(productos__activo=True))
    ).filter(n__gt=0)
    productos = Producto.objects.visibles().select_related("categoria")

    actual = None
    slug = request.GET.get("categoria")
    if slug:
        actual = get_object_or_404(Categoria, slug=slug, activa=True)
        productos = productos.filter(categoria=actual)

    q = request.GET.get("q", "").strip()
    if q:
        for palabra in q.split():
            productos = productos.filter(
                Q(nombre__icontains=palabra)
                | Q(referencia__icontains=palabra)
                | Q(marca__icontains=palabra)
                | Q(compatibilidad__icontains=palabra)
                | Q(descripcion__icontains=palabra)
                | Q(compatibles__marca__icontains=palabra)
                | Q(compatibles__modelo__icontains=palabra)
                | Q(compatibles__caja__icontains=palabra)
            ).distinct()

    pagina = Paginator(productos, POR_PAGINA).get_page(request.GET.get("pagina"))
    return render(
        request,
        "tienda/catalogo.html",
        {"categorias": categorias, "actual": actual, "q": q, "pagina": pagina},
    )


def producto(request, slug):
    producto = get_object_or_404(Producto.objects.visibles().select_related("categoria"), slug=slug)
    relacionados = (
        Producto.objects.visibles()
        .filter(categoria=producto.categoria)
        .exclude(pk=producto.pk)
        .select_related("categoria")[:4]
    )
    return render(
        request,
        "tienda/producto.html",
        {
            "producto": producto,
            "compatibles": producto.compatibles.all(),
            "fotos": producto.fotos.all(),
            "relacionados": relacionados,
            "en_carrito": Carrito(request).cantidad_de(producto),
        },
    )


def _volver(request, defecto="tienda:carrito"):
    destino = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        return redirect(destino)
    return redirect(defecto)


def _cantidad(request):
    try:
        return int(request.POST.get("cantidad", 1))
    except (TypeError, ValueError):
        return 1


@solo_clientes
@require_POST
def agregar(request, pk):
    producto = get_object_or_404(Producto.objects.visibles(), pk=pk)
    carrito = Carrito(request)
    antes = carrito.cantidad_de(producto)
    pedidas = max(1, _cantidad(request))
    quedo = carrito.agregar(producto, pedidas)
    agregadas = quedo - antes

    if not producto.se_vende_en_linea:
        texto, ok = "Este producto no se vende en línea. Escríbenos para cotizarlo.", False
    elif agregadas <= 0:
        texto, ok = f"Ya tienes en el carrito todas las unidades disponibles de {producto.nombre}.", False
    elif agregadas < pedidas:
        texto, ok = (f"Solo quedaban {agregadas} unidad{'es' if agregadas != 1 else ''} más de {producto.nombre}: "
                     f"ya tienes {quedo} en el carrito."), True
    elif agregadas > 1:
        texto, ok = f"Agregaste {agregadas} unidades de {producto.nombre} al carrito.", True
    else:
        texto, ok = f"Agregaste {producto.nombre} al carrito.", True

    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": ok, "mensaje": texto, "unidades": carrito.unidades})
    (messages.success if ok else messages.warning)(request, texto)
    return _volver(request)


@solo_clientes
@require_POST
def actualizar(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    Carrito(request).poner(producto, max(0, _cantidad(request)))
    return redirect("tienda:carrito")


@solo_clientes
@require_POST
def quitar(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    Carrito(request).poner(producto, 0)
    messages.info(request, f"Quitaste {producto.nombre} del carrito.")
    return redirect("tienda:carrito")


def _totales(lineas):
    subtotal = sum(l["producto"].precio_base * l["cantidad"] for l in lineas)
    iva = sum(l["producto"].iva * l["cantidad"] for l in lineas)
    return {"subtotal": subtotal, "iva": iva, "total": subtotal + iva}


@solo_clientes
def carrito(request):
    lineas = Carrito(request).lineas()
    return render(request, "tienda/carrito.html", {"lineas": lineas, **_totales(lineas)})


@solo_clientes
@login_required
@require_POST
def comprar(request):
    """Los dos botones del carrito: «Pagar» (modo=web) y «Comprar por WhatsApp» (modo=whatsapp)."""
    canal = Pedido.Canal.WHATSAPP if request.POST.get("modo") == "whatsapp" else Pedido.Canal.WEB
    carrito = Carrito(request)
    if not carrito.lineas():
        messages.info(request, "Tu carrito está vacío.")
        return redirect("tienda:catalogo")
    try:
        pedido = crear_pedido(request.user, carrito, canal=canal)
    except SinStock as e:
        messages.error(
            request,
            f"Mientras comprabas se agotaron unidades de: {', '.join(e.nombres)}. Revisa tu carrito.",
        )
        return redirect("tienda:carrito")
    enviar_pedido_recibido(pedido)
    if canal == Pedido.Canal.WHATSAPP:
        return redirect(f"{pedido_url(pedido)}?abrir=whatsapp")
    return redirect(pedido_url(pedido))


def pedido_url(pedido):
    return reverse("tienda:pago", args=[pedido.pk])


@solo_clientes
@login_required
def pago(request, pk):
    """Pantalla del pedido recién hecho: pagar, «Ya pagué», o el resultado."""
    pedido = get_object_or_404(request.user.pedidos.prefetch_related("items"), pk=pk)

    form = None
    if pedido.puede_reportar_pago and pedido.canal == Pedido.Canal.WEB:
        # Los datos guardados en el perfil llenan solos el formulario
        guardados = {c: getattr(request.user, c) for c in ("telefono", "direccion", "ciudad")}
        inicial = {c: v for c, v in guardados.items() if v and not getattr(pedido, c)}
        form = EntregaForm(request.POST or None, instance=pedido, initial=inicial)
        if request.method == "POST" and form.is_valid():
            form.save()
            recordar_datos_entrega(pedido)
            try:
                reportar_pago(pedido)
            except CambioNoPermitido:
                messages.error(request, "Este pedido ya no está esperando el pago.")
            else:
                enviar_pago_reportado(pedido)
                messages.success(request, "Gracias. Revisaremos tu pago y te avisaremos por correo.")
            return redirect("tienda:pago", pk=pedido.pk)

    segundos = 0
    if pedido.vence_en and pedido.puede_reportar_pago:
        segundos = max(0, int((pedido.vence_en - timezone.now()).total_seconds()))

    return render(
        request,
        "tienda/pago.html",
        {
            "pedido": pedido,
            "form": form,
            "segundos": segundos,
            "abrir_whatsapp": request.GET.get("abrir") == "whatsapp"
            and pedido.canal == Pedido.Canal.WHATSAPP
            and pedido.estado == Pedido.Estado.PENDIENTE,
            "enlace_compra": whatsapp.enlace_compra(pedido),
            "enlace_consulta": whatsapp.enlace_consulta(pedido),
        },
    )


@solo_clientes
@login_required
@require_POST
def ya_pague(request, pk):
    """«Ya pagué» de un pedido por WhatsApp (el de la web va con el formulario de entrega)."""
    pedido = get_object_or_404(request.user.pedidos, pk=pk)
    try:
        reportar_pago(pedido)
    except CambioNoPermitido:
        messages.error(request, "Este pedido ya no está esperando el pago.")
    else:
        enviar_pago_reportado(pedido)
        messages.success(request, "Gracias. Revisaremos tu pago y te avisaremos por correo.")
    return _volver(request, defecto=pedido.get_absolute_url())
