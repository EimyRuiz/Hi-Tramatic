from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "citas"

urlpatterns = [
    path("agendar/", views.agendar, name="agendar"),
    path("franjas/", views.franjas, name="franjas"),
    path("<int:pk>/reprogramar/", views.reprogramar, name="reprogramar"),
    path("<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    # El calendario vive ahora en el panel; la dirección vieja sigue funcionando.
    path("gestion/calendario/", RedirectView.as_view(pattern_name="gestion:citas", query_string=True), name="calendario"),
]
