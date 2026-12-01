"""Correos de las citas. Un fallo al enviar nunca debe romper la reserva."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.utils import formats

from .disponibilidad import formato_hora

logger = logging.getLogger(__name__)

FORMATO_FECHA = r"l j \d\e F \d\e Y"


def _enviar(asunto, cuerpo, destinatario):
    try:
        send_mail(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, [destinatario])
    except Exception:  # noqa: BLE001 - se registra y la reserva continúa
        logger.exception("No se pudo enviar el correo a %s", destinatario)
        return False
    return True


def _detalle(cita):
    t = settings.TALLER
    return (
        f"Fecha: {formats.date_format(cita.fecha, FORMATO_FECHA)}\n"
        f"Hora: {formato_hora(cita.hora)}\n"
        f"Tipo: {cita.get_tipo_display()}\n"
        f"Vehículo: {cita.vehiculo}\n"
        f"Lugar: {t['direccion']}, {t['ciudad']}\n"
    )


def _pie():
    t = settings.TALLER
    horas = settings.CITAS["HORAS_LIMITE_CAMBIO"]
    return (
        f"Puedes cancelar o reprogramar desde tu cuenta hasta {horas} horas antes de la cita. "
        f"Si necesitas ayuda, escríbenos por WhatsApp al {t['telefono_visible']}.\n\n"
        f"{t['nombre']}\n"
    )


def enviar_confirmacion(cita):
    cuerpo = (
        f"Hola {cita.cliente.first_name or ''},\n\n"
        "Tu cita en HI-TRAMATIC quedó confirmada:\n\n"
        f"{_detalle(cita)}\n{_pie()}"
    )
    return _enviar("Tu cita en HI-TRAMATIC está confirmada", cuerpo, cita.cliente.email)


def enviar_recordatorio(cita):
    cuerpo = (
        f"Hola {cita.cliente.first_name or ''},\n\n"
        "Te recordamos que mañana tienes una cita en HI-TRAMATIC:\n\n"
        f"{_detalle(cita)}\n{_pie()}"
    )
    return _enviar("Recordatorio: tu cita es mañana en HI-TRAMATIC", cuerpo, cita.cliente.email)


def enviar_pospuesta(cita):
    nota = f"\nMotivo: {cita.nota_taller}\n" if cita.nota_taller else ""
    cuerpo = (
        f"Hola {cita.cliente.first_name or ''},\n\n"
        "Tuvimos que mover tu cita en HI-TRAMATIC. La nueva fecha es:\n\n"
        f"{_detalle(cita)}{nota}\n"
        "Si esta fecha no te sirve, puedes reprogramarla desde tu cuenta o escribirnos por WhatsApp.\n\n"
        f"{settings.TALLER['nombre']}\n"
    )
    return _enviar("Tu cita en HI-TRAMATIC fue pospuesta", cuerpo, cita.cliente.email)


def enviar_cancelada(cita):
    """El taller canceló la cita."""
    nota = f"\nMotivo: {cita.nota_taller}\n" if cita.nota_taller else ""
    cuerpo = (
        f"Hola {cita.cliente.first_name or ''},\n\n"
        "Tuvimos que cancelar tu cita en HI-TRAMATIC:\n\n"
        f"{_detalle(cita)}{nota}\n"
        "Puedes agendar una nueva desde la web o escribirnos por WhatsApp al "
        f"{settings.TALLER['telefono_visible']}.\n\n"
        f"{settings.TALLER['nombre']}\n"
    )
    return _enviar("Tu cita en HI-TRAMATIC fue cancelada", cuerpo, cita.cliente.email)
