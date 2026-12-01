"""Correos de la tienda. Un fallo al enviar nunca debe romper el pedido."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .templatetags.tienda_extras import pesos

logger = logging.getLogger(__name__)


def _enviar(asunto, cuerpo, destinatarios):
    try:
        send_mail(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, destinatarios)
    except Exception:  # noqa: BLE001 - se registra y el pedido continúa
        logger.exception("No se pudo enviar el correo a %s", destinatarios)
        return False
    return True


def _detalle(pedido):
    lineas = []
    for i in pedido.items.all():
        ref = f" ({i.referencia})" if i.referencia else ""
        lineas.append(f"  {i.cantidad} x {i.nombre}{ref}: {pesos(i.subtotal)}")
    texto = (
        f"Pedido {pedido.codigo}\n"
        + "\n".join(lineas)
        + f"\nSubtotal sin IVA: {pesos(pedido.subtotal)}"
        f"\nIVA: {pesos(pedido.iva)}"
        f"\nTotal: {pesos(pedido.total)}\n"
    )
    if pedido.guia:
        texto += f"Guía de envío: {pedido.transportadora} {pedido.guia}\n"
    return texto


def _hora(valor):
    return timezone.localtime(valor).strftime("%I:%M %p").lstrip("0").lower()


def enviar_pedido_recibido(pedido):
    t = settings.TALLER
    if pedido.canal == pedido.Canal.WHATSAPP:
        siguiente = (
            "Acordaremos el pago y la entrega por WhatsApp. "
            f"Te separamos los productos por {settings.PEDIDO_HORAS_WHATSAPP} horas.\n"
        )
    else:
        siguiente = (
            f"Para pagar, haz la transferencia a:\n{settings.TIENDA['datos_transferencia']}\n\n"
            f"Tienes hasta las {_hora(pedido.vence_en)} ({settings.PEDIDO_MINUTOS_PAGO} minutos). "
            "Cuando pagues, pulsa «Ya pagué» en la página del pedido para que no se cancele.\n"
        )
    cuerpo = (
        f"Hola {pedido.cliente.first_name or ''},\n\n"
        "Recibimos tu pedido en HI-TRAMATIC:\n\n"
        f"{_detalle(pedido)}\n{siguiente}\n"
        "Puedes ver el estado del pedido en tu cuenta.\n\n"
        f"{t['nombre']}\n"
    )
    _enviar(f"Recibimos tu pedido {pedido.codigo}", cuerpo, [pedido.cliente.email])

    aviso = (
        f"Nuevo pedido por {pedido.get_canal_display()} de {pedido.cliente.nombre_completo} "
        f"({pedido.cliente.email}, {pedido.telefono or 'sin celular'}).\n\n"
        f"{_detalle(pedido)}"
    )
    _enviar(f"Nuevo pedido {pedido.codigo} ({pedido.get_canal_display()})", aviso, [t["correo"]])


def enviar_pago_reportado(pedido):
    """Aviso al taller: un cliente pulsó «Ya pagué»."""
    aviso = (
        f"{pedido.cliente.nombre_completo} ({pedido.cliente.email}) dice que ya pagó el pedido "
        f"{pedido.codigo} por {pesos(pedido.total)}. Revisa el pago y confírmalo o recházalo.\n"
    )
    _enviar(f"Pago por revisar: pedido {pedido.codigo}", aviso, [settings.TALLER["correo"]])


def enviar_cambio_estado(pedido):
    nota = f"\nMensaje del taller: {pedido.nota_taller}\n" if pedido.nota_taller else ""
    cuerpo = (
        f"Hola {pedido.cliente.first_name or ''},\n\n"
        f"Tu pedido {pedido.codigo} cambió de estado: {pedido.estado_texto}.\n{nota}\n"
        f"{_detalle(pedido)}\n"
        f"Si tienes dudas, escríbenos por WhatsApp al {settings.TALLER['telefono_visible']}.\n\n"
        f"{settings.TALLER['nombre']}\n"
    )
    return _enviar(
        f"Tu pedido {pedido.codigo}: {pedido.estado_texto}", cuerpo, [pedido.cliente.email]
    )
