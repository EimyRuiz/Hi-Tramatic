from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "HI-TRAMATIC · Administración"
admin.site.site_title = "HI-TRAMATIC"
admin.site.index_title = "Panel de control"

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("cuenta/", include("cuentas.urls")),
    path("citas/", include("citas.urls")),
    path("tienda/", include("tienda.urls")),
    path("gestion/", include("gestion.urls")),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
