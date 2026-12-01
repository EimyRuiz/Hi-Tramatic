from django.contrib import messages

from .vencimientos import atender_vencidos

# Rutas donde el cliente ve sus pedidos o su carrito.
PREFIJOS = ("/tienda/", "/cuenta/")


class PedidosVencidosMiddleware:
    """Al abrir la tienda o la cuenta, cancela los pedidos vencidos de ese cliente
    y devuelve sus productos al carrito, para que nunca vea uno vencido como vigente."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and request.path.startswith(PREFIJOS):
            for pedido in atender_vencidos(request):
                messages.warning(
                    request,
                    f"El pedido {pedido.codigo} venció sin pago y se canceló. "
                    "Sus productos volvieron a tu carrito.",
                )
        return self.get_response(request)
