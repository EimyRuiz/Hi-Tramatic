"""Enlaces de WhatsApp con el mensaje ya escrito. El número sale de settings.TALLER["whatsapp"]."""
from urllib.parse import quote

from django.conf import settings

from .templatetags.tienda_extras import pesos


def enlace(texto):
    return f"https://wa.me/{settings.TALLER['whatsapp']}?text={quote(texto)}"


def _lineas(pedido):
    lineas = []
    for i in pedido.items.all():
        ref = f" (Ref. {i.referencia})" if i.referencia else ""
        lineas.append(f"• {i.cantidad} x {i.nombre}{ref}: {pesos(i.subtotal)}")
    return "\n".join(lineas)


def mensaje_compra(pedido):
    """«Comprar por WhatsApp»: el cliente abre el chat con su pedido para acordar el pago."""
    return (
        f"Hola HI-TRAMATIC, quiero comprar. Pedido {pedido.codigo}:\n"
        f"{_lineas(pedido)}\n"
        f"Total: {pesos(pedido.total)} (IVA incluido)"
    )


def mensaje_consulta(pedido):
    """«Preguntar por mi pedido»: número, estado y total de ESE pedido."""
    guia = f"\nGuía: {pedido.transportadora} {pedido.guia}" if pedido.guia else ""
    return (
        f"Hola HI-TRAMATIC, quiero preguntar por mi pedido {pedido.codigo}.\n"
        f"Estado: {pedido.estado_texto}\n"
        f"Total: {pesos(pedido.total)}{guia}"
    )


def enlace_compra(pedido):
    return enlace(mensaje_compra(pedido))


def enlace_consulta(pedido):
    return enlace(mensaje_consulta(pedido))
