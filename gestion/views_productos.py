"""Productos, categorías e inventario en el panel.

Ver pide tienda.view_producto / view_categoria. Crear pide add_, y editar, desactivar o
ajustar stock piden change_ (el Supervisor no tiene ninguno de los dos).
No se borran productos: se desactivan, para no romper pedidos ni el historial.
"""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from tienda import inventario
from tienda.models import Categoria, Producto

from .forms_productos import AjusteStockForm, CategoriaForm, CompatibilidadFormSet, FotoFormSet, ProductoForm
from .permisos import requiere_permiso

VER, CREAR, CAMBIAR = "tienda.view_producto", "tienda.add_producto", "tienda.change_producto"
POR_PAGINA = 30


@requiere_permiso(VER)
def lista(request):
    qs = Producto.objects.select_related("categoria").order_by("-activo", "nombre")
    f = {
        "q": request.GET.get("q", "").strip(),
        "categoria": request.GET.get("categoria", ""),
        "estado": request.GET.get("estado", ""),
    }
    if f["q"]:
        for palabra in f["q"].split():
            qs = qs.filter(
                Q(nombre__icontains=palabra) | Q(referencia__icontains=palabra) | Q(marca__icontains=palabra)
                | Q(compatibles__marca__icontains=palabra) | Q(compatibles__modelo__icontains=palabra)
                | Q(compatibles__caja__icontains=palabra)
            ).distinct()
    if f["categoria"].isdigit():
        qs = qs.filter(categoria_id=int(f["categoria"]))
    if f["estado"] == "activos":
        qs = qs.filter(activo=True)
    elif f["estado"] == "inactivos":
        qs = qs.filter(activo=False)
    elif f["estado"] == "stock_bajo":
        qs = qs.filter(activo=True, precio_base__isnull=False, stock__lte=F("stock_minimo"))
    elif f["estado"] == "consultar":
        qs = qs.filter(precio_base__isnull=True)

    pagina = Paginator(qs, POR_PAGINA).get_page(request.GET.get("pagina"))
    filtros_url = "&".join(f"{k}={v}" for k, v in f.items() if v)
    return render(request, "gestion/productos.html", {
        "seccion": "productos", "pagina": pagina, "f": f, "filtros_url": filtros_url,
        "categorias": Categoria.objects.order_by("orden", "nombre"),
    })


@requiere_permiso(VER)
def detalle(request, pk):
    producto = get_object_or_404(Producto.objects.select_related("categoria"), pk=pk)
    return render(request, "gestion/producto.html", {
        "seccion": "productos",
        "producto": producto,
        "compatibles": producto.compatibles.all(),
        "fotos": producto.fotos.all(),
        "movimientos": producto.movimientos.select_related("pedido", "usuario")[:30],
        "ajuste": AjusteStockForm(),
    })


def _formulario(request, producto=None):
    form = ProductoForm(request.POST or None, request.FILES or None, instance=producto)
    compat = CompatibilidadFormSet(request.POST or None, instance=producto or Producto(), prefix="compat")
    fotos = FotoFormSet(request.POST or None, request.FILES or None, instance=producto or Producto(), prefix="fotos")
    if request.method == "POST" and form.is_valid() and compat.is_valid() and fotos.is_valid():
        with transaction.atomic():
            nuevo = producto is None
            producto = form.save()
            compat.instance = fotos.instance = producto
            compat.save()
            fotos.save()
            if nuevo:
                inventario.registrar_inicial(producto, request.user)
        messages.success(request, f"Producto «{producto.nombre}» {'creado' if nuevo else 'guardado'}.")
        return redirect("gestion:producto", pk=producto.pk)
    return render(request, "gestion/producto_form.html", {
        "seccion": "productos", "form": form, "compat": compat, "fotos": fotos, "producto": producto,
    })


@requiere_permiso(VER, CREAR)
def nuevo(request):
    return _formulario(request)


@requiere_permiso(VER, CAMBIAR)
def editar(request, pk):
    return _formulario(request, get_object_or_404(Producto, pk=pk))


@requiere_permiso(VER, CAMBIAR)
@require_POST
def cambiar_activo(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    producto.activo = not producto.activo
    producto.save(update_fields=["activo", "actualizado"])
    if producto.activo:
        messages.success(request, f"«{producto.nombre}» vuelve a estar visible en la tienda.")
    else:
        messages.success(request, f"«{producto.nombre}» quedó oculto de la tienda. Los pedidos que ya lo tienen no cambian.")
    if request.POST.get("volver") == "lista":
        return redirect("gestion:productos")
    return redirect("gestion:producto", pk=pk)


@requiere_permiso(VER, CAMBIAR)
@require_POST
def ajustar_stock(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    form = AjusteStockForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        try:
            mov = inventario.ajustar(producto, d["tipo"], d["cantidad"], request.user, d["nota"])
        except inventario.StockInsuficiente as e:
            messages.error(request, f"No se puede restar {d['cantidad']}: {e}")
        else:
            messages.success(request, f"Stock actualizado: {mov.cantidad:+d}. Ahora hay {mov.stock_resultante}.")
    else:
        messages.error(request, "Revisa el ajuste: escribe cuántas unidades y si suma o resta.")
    return redirect("gestion:producto", pk=pk)


# ------------------------------------------------------------------ categorías
@requiere_permiso("tienda.view_categoria")
def categorias(request):
    form = None
    if request.user.has_perm("tienda.add_categoria"):
        form = CategoriaForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            c = form.save()
            messages.success(request, f"Categoría «{c.nombre}» creada.")
            return redirect("gestion:categorias")
    elif request.method == "POST":
        raise PermissionDenied
    lista = Categoria.objects.annotate(
        n=Count("productos"), visibles=Count("productos", filter=Q(productos__activo=True))
    ).order_by("orden", "nombre")
    return render(request, "gestion/categorias.html", {"seccion": "productos", "categorias": lista, "form": form})


@requiere_permiso("tienda.view_categoria", "tienda.change_categoria")
def categoria_editar(request, pk):
    categoria = get_object_or_404(Categoria, pk=pk)
    form = CategoriaForm(request.POST or None, instance=categoria)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Categoría guardada.")
        return redirect("gestion:categorias")
    return render(request, "gestion/categoria_form.html", {"seccion": "productos", "form": form, "categoria": categoria})
