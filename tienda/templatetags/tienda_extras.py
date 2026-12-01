from django import template

register = template.Library()


@register.filter
def pesos(valor):
    """1250000 -> "$ 1.250.000" (formato colombiano)."""
    if valor is None or valor == "":
        return ""
    return "$ " + f"{int(valor):,}".replace(",", ".")
