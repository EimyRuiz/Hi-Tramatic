from django.urls import path

from . import views

app_name = "tienda"

urlpatterns = [
    path("", views.catalogo, name="catalogo"),
    path("carrito/", views.carrito, name="carrito"),
    path("carrito/agregar/<int:pk>/", views.agregar, name="agregar"),
    path("carrito/actualizar/<int:pk>/", views.actualizar, name="actualizar"),
    path("carrito/quitar/<int:pk>/", views.quitar, name="quitar"),
    path("comprar/", views.comprar, name="comprar"),
    path("pedido/<int:pk>/", views.pago, name="pago"),
    path("pedido/<int:pk>/ya-pague/", views.ya_pague, name="ya_pague"),
    path("<slug:slug>/", views.producto, name="producto"),
]
