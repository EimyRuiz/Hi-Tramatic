from .carrito import Carrito


def carrito(request):
    """Número de unidades en el carrito, para el ícono del menú."""
    if not hasattr(request, "session"):
        return {}
    return {"carrito_unidades": Carrito(request).unidades}
