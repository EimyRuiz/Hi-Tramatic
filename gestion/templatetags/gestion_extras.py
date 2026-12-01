import re

from django import template

register = template.Library()


@register.filter
def wa_cliente(telefono):
    """Celular del cliente -> número para wa.me (Colombia: 3001234567 -> 573001234567)."""
    digitos = re.sub(r"\D", "", telefono or "")
    if len(digitos) == 10 and digitos.startswith("3"):
        return "57" + digitos
    return digitos
