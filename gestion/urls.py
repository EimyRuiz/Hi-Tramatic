from django.urls import path

from citas.views import calendario

from . import views, views_citas, views_pedidos, views_productos, views_usuarios

app_name = "gestion"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    # Citas
    path("citas/", calendario, name="citas"),
    path("citas/<int:pk>/", views_citas.detalle, name="cita"),
    path("citas/<int:pk>/posponer/", views_citas.posponer, name="cita_posponer"),
    path("citas/<int:pk>/franjas/", views_citas.franjas, name="cita_franjas"),
    path("citas/<int:pk>/confirmar/", views_citas.confirmar, name="cita_confirmar"),
    path("citas/<int:pk>/completar/", views_citas.completar, name="cita_completar"),
    path("citas/<int:pk>/cancelar/", views_citas.cancelar, name="cita_cancelar"),
    # Productos e inventario
    path("productos/", views_productos.lista, name="productos"),
    path("productos/nuevo/", views_productos.nuevo, name="producto_nuevo"),
    path("productos/<int:pk>/", views_productos.detalle, name="producto"),
    path("productos/<int:pk>/editar/", views_productos.editar, name="producto_editar"),
    path("productos/<int:pk>/activo/", views_productos.cambiar_activo, name="producto_activo"),
    path("productos/<int:pk>/stock/", views_productos.ajustar_stock, name="producto_stock"),
    path("categorias/", views_productos.categorias, name="categorias"),
    path("categorias/<int:pk>/editar/", views_productos.categoria_editar, name="categoria_editar"),
    # Pedidos y ventas
    path("pedidos/", views_pedidos.lista, name="pedidos"),
    path("pedidos/<int:pk>/", views_pedidos.detalle, name="pedido"),
    path("pedidos/<int:pk>/confirmar-pago/", views_pedidos.confirmar, name="pedido_confirmar"),
    path("pedidos/<int:pk>/rechazar-pago/", views_pedidos.rechazar, name="pedido_rechazar"),
    path("pedidos/<int:pk>/estado/", views_pedidos.estado, name="pedido_estado"),
    path("pedidos/<int:pk>/envio/", views_pedidos.envio, name="pedido_envio"),
    path("pedidos/<int:pk>/cancelar/", views_pedidos.cancelar, name="pedido_cancelar"),
    path("pedidos/<int:pk>/comprobante.pdf", views_pedidos.comprobante_pdf, name="pedido_comprobante"),
    path("ventas/", views_pedidos.ventas, name="ventas"),
    # Usuarios (solo Superadmin)
    path("usuarios/", views_usuarios.lista, name="usuarios"),
    path("usuarios/<int:pk>/", views_usuarios.detalle, name="usuario"),
    path("usuarios/<int:pk>/rol/", views_usuarios.cambiar_rol, name="usuario_rol"),
    path("usuarios/<int:pk>/activo/", views_usuarios.cambiar_activo, name="usuario_activo"),
]
