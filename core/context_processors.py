from django.conf import settings


def taller(request):
    """Pone los datos del taller y las reglas de citas en todas las plantillas."""
    return {
        "TALLER": settings.TALLER,
        "CITAS_CFG": settings.CITAS,
        "TIENDA": settings.TIENDA,
        "PEDIDO_MINUTOS_PAGO": settings.PEDIDO_MINUTOS_PAGO,
        "PEDIDO_HORAS_WHATSAPP": settings.PEDIDO_HORAS_WHATSAPP,
    }



def modal_cuentas(request):
    """Formularios vacíos para el modal de ingreso y registro (solo visitantes)."""
    user = getattr(request, "user", None)
    if user is None or user.is_authenticated:
        return {}
    from cuentas.forms import LoginForm, RegistroForm

    return {
        "modal_login_form": LoginForm(request, auto_id="modal-login-%s"),
        "modal_registro_form": RegistroForm(auto_id="modal-registro-%s"),
    }
