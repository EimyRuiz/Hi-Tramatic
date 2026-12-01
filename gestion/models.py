from django.db import models


class Panel(models.Model):
    """No guarda datos: solo existe para tener los permisos propios del panel de gestión."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("acceder", "Entrar al panel de gestión"),
            ("ver_ventas", "Ver ventas y totales por período"),
            ("ver_comprobante", "Ver el comprobante de venta en PDF"),
            ("generar_comprobante", "Generar y descargar el comprobante de venta en PDF"),
            ("gestionar_usuarios", "Ver usuarios y asignar roles del personal"),
        ]
