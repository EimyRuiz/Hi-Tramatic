from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _sincronizar(sender, **kwargs):
    from .roles import sincronizar_roles

    sincronizar_roles()


class GestionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gestion"
    verbose_name = "Panel de gestión"

    def ready(self):
        # Después de migrar (cuando ya existen todos los permisos) se dejan los roles al día.
        post_migrate.connect(_sincronizar, sender=self, dispatch_uid="gestion_roles")
