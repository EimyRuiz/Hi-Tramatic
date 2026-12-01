from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "cuentas"

urlpatterns = [
    path("", views.panel, name="panel"),
    path("perfil/", views.perfil, name="perfil"),
    path("vehiculos/", views.vehiculos, name="vehiculos"),
    path("vehiculos/nuevo/", views.vehiculo_form, name="vehiculo_nuevo"),
    path("vehiculos/<int:pk>/editar/", views.vehiculo_form, name="vehiculo_editar"),
    path("vehiculos/<int:pk>/borrar/", views.vehiculo_borrar, name="vehiculo_borrar"),
    path("pedidos/", views.pedidos, name="pedidos"),
    path("pedidos/preguntar/", views.preguntar_pedido, name="preguntar_pedido"),
    path("pedidos/<int:pk>/", views.pedido, name="pedido"),
    path("pedidos/<int:pk>/whatsapp/", views.pedido_whatsapp, name="pedido_whatsapp"),
    path("pedidos/<int:pk>/comprobante.pdf", views.pedido_comprobante, name="pedido_comprobante"),
    path(
        "ingresar/",
        views.IngresarView.as_view(),
        name="login",
    ),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("registro/", views.registro, name="registro"),
    path(
        "recuperar/",
        auth_views.PasswordResetView.as_view(
            template_name="cuentas/password_reset_form.html",
            email_template_name="cuentas/password_reset_email.txt",
            subject_template_name="cuentas/password_reset_subject.txt",
            success_url=reverse_lazy("cuentas:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "recuperar/enviado/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="cuentas/password_reset_done.html"
        ),
        name="password_reset_done",
    ),
    path(
        "recuperar/listo/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="cuentas/password_reset_complete.html"
        ),
        name="password_reset_complete",
    ),
    path(
        "recuperar/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="cuentas/password_reset_confirm.html",
            success_url=reverse_lazy("cuentas:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
]
