"""Reglas de negocio de las citas que necesitan la base de datos."""
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from cuentas.models import Vehiculo

from . import disponibilidad as disp
from .models import ESTADOS_ACTIVOS, Cita, DiaNoLaborable


def fecha_cerrada(fecha):
    """Domingos (según el horario) y días marcados como no laborables."""
    if fecha.weekday() not in settings.CITAS["HORARIO"]:
        return True
    return DiaNoLaborable.objects.filter(fecha=fecha).exists()


def _reservable(fecha):
    cfg = settings.CITAS
    return disp.fecha_reservable(
        fecha, timezone.localdate(), cfg["MIN_DIAS_ANTICIPACION"], cfg["MAX_DIAS_ANTICIPACION"]
    )


def motivo_sin_franjas(fecha):
    if not _reservable(fecha):
        return (
            "Las citas se agendan a partir de mañana y hasta con "
            f"{settings.CITAS['MAX_DIAS_ANTICIPACION']} días de anticipación."
        )
    if fecha_cerrada(fecha):
        return "Ese día el taller está cerrado."
    return "Ese día ya no hay horarios disponibles."


def franjas_disponibles(fecha, duracion_min=None, excluir_cita_id=None):
    """Horas (datetime.time) en que se puede agendar una cita ese día."""
    cfg = settings.CITAS
    duracion_min = duracion_min or cfg["DURACION_MIN"]
    if not _reservable(fecha) or fecha_cerrada(fecha):
        return []

    ocupadas = Cita.objects.filter(fecha=fecha, estado__in=ESTADOS_ACTIVOS)
    if excluir_cita_id:
        ocupadas = ocupadas.exclude(pk=excluir_cita_id)
    ocupadas = list(ocupadas.values_list("hora", "duracion_min"))

    return [
        hora
        for hora in disp.franjas_del_dia(fecha, cfg["HORARIO"], cfg["PASO_MIN"])
        if disp.cabe_en_horario(fecha, hora, duracion_min, cfg["HORARIO"])
        and disp.hay_cupo(hora, duracion_min, ocupadas, cfg["CAPACIDAD"])
    ]


def obtener_o_crear_vehiculo(usuario, marca, modelo, anio):
    existente = Vehiculo.objects.filter(
        usuario=usuario, marca__iexact=marca, modelo__iexact=modelo, anio=anio
    ).first()
    return existente or Vehiculo.objects.create(
        usuario=usuario, marca=marca, modelo=modelo, anio=anio
    )


class HoraOcupada(Exception):
    """Otra cita activa ya tomó esa fecha y hora (por ejemplo, otro cliente un instante antes)."""

    MENSAJE = "Esa hora acaba de ser tomada por otra persona. Elige otra."

    def __init__(self, mensaje=MENSAJE):
        super().__init__(mensaje)


class VehiculoYaAgendado(Exception):
    """El vehículo ya tiene otra cita activa ese mismo día."""

    def __init__(self, otra):
        self.otra = otra
        super().__init__(
            f"Ya tienes una cita para tu {otra.vehiculo} ese día ({otra.hora_texto}). "
            "Elige otro día o reprograma esa cita desde tu cuenta."
        )


def cita_del_vehiculo_ese_dia(vehiculo, fecha, excluir_cita_id=None):
    """La cita activa que ya tiene ese vehículo en esa fecha (o None)."""
    citas = Cita.objects.filter(vehiculo=vehiculo, fecha=fecha, estado__in=ESTADOS_ACTIVOS)
    if excluir_cita_id:
        citas = citas.exclude(pk=excluir_cita_id)
    return citas.select_related("vehiculo").first()


def _exigir_vehiculo_libre(vehiculo, fecha, excluir_cita_id=None):
    otra = cita_del_vehiculo_ese_dia(vehiculo, fecha, excluir_cita_id)
    if otra:
        raise VehiculoYaAgendado(otra)


def _guardar_sin_choque(cita, **kwargs):
    """Guarda la cita; si la base de datos rechaza la franja por estar tomada, lanza HoraOcupada."""
    try:
        with transaction.atomic():
            cita.save(**kwargs)
    except IntegrityError as e:
        # Dos envíos a la vez: puede chocar la franja o el día del vehículo.
        otra = cita_del_vehiculo_ese_dia(cita.vehiculo, cita.fecha, cita.pk)
        if otra:
            raise VehiculoYaAgendado(otra) from e
        raise HoraOcupada() from e


@transaction.atomic
def crear_cita(usuario, *, tipo, marca, modelo, anio, falla, fecha, hora):
    duracion = settings.CITAS["DURACION_MIN"]
    vehiculo = obtener_o_crear_vehiculo(usuario, marca, modelo, anio)
    # Un vehículo solo puede tener una cita activa por día.
    _exigir_vehiculo_libre(vehiculo, fecha)
    # Se vuelve a revisar justo antes de guardar: el formulario pudo validarse hace un rato.
    if hora not in franjas_disponibles(fecha, duracion):
        raise HoraOcupada()
    cita = Cita(
        cliente=usuario,
        vehiculo=vehiculo,
        tipo=tipo,
        fecha=fecha,
        hora=hora,
        duracion_min=duracion,
        falla=falla,
    )
    _guardar_sin_choque(cita)
    return cita


@transaction.atomic
def reprogramar_cita(cita, fecha, hora):
    """El cliente mueve su propia cita a otra franja libre."""
    _exigir_vehiculo_libre(cita.vehiculo, fecha, cita.pk)
    if hora not in franjas_disponibles(fecha, cita.duracion_min, cita.pk):
        raise HoraOcupada()
    cita.fecha, cita.hora = fecha, hora
    cita.estado = Cita.Estado.CONFIRMADA
    cita.nota_taller = ""
    cita.recordatorio_enviado = False
    _guardar_sin_choque(cita)
    return cita


# --------------------------------------------------------------------------
# Acciones del personal (panel de gestión y admin de Django usan las mismas)
# --------------------------------------------------------------------------
class CitaNoModificable(Exception):
    """La cita no está en un estado que permita esa acción."""


def franjas_para_personal(fecha, duracion_min, excluir_cita_id=None):
    """Como franjas_disponibles, pero el personal puede usar hoy y cualquier fecha futura.

    Se respetan el horario, los días cerrados y el cupo. Hoy solo se ofrecen horas que no han pasado.
    """
    cfg = settings.CITAS
    hoy = timezone.localdate()
    if fecha < hoy or fecha_cerrada(fecha):
        return []
    ocupadas = Cita.objects.filter(fecha=fecha, estado__in=ESTADOS_ACTIVOS)
    if excluir_cita_id:
        ocupadas = ocupadas.exclude(pk=excluir_cita_id)
    ocupadas = list(ocupadas.values_list("hora", "duracion_min"))
    ahora = timezone.localtime().time()
    return [
        hora
        for hora in disp.franjas_del_dia(fecha, cfg["HORARIO"], cfg["PASO_MIN"])
        if (fecha > hoy or hora > ahora)
        and disp.cabe_en_horario(fecha, hora, duracion_min, cfg["HORARIO"])
        and disp.hay_cupo(hora, duracion_min, ocupadas, cfg["CAPACIDAD"])
    ]


def marcar_pospuesta(cita):
    """Una cita activa que cambia de fecha u hora queda «pospuesta» y se vuelve a recordar."""
    cita.recordatorio_enviado = False
    if cita.estado == Cita.Estado.CONFIRMADA:
        cita.estado = Cita.Estado.POSPUESTA


def _exigir_activa(cita):
    if not cita.es_activa:
        raise CitaNoModificable(f"La cita está {cita.get_estado_display().lower()}: ya no se puede cambiar.")


@transaction.atomic
def posponer_cita(cita, fecha, hora, nota=""):
    """El taller mueve la cita. Devuelve True si el correo al cliente salió."""
    from .emails import enviar_pospuesta

    _exigir_activa(cita)
    _exigir_vehiculo_libre(cita.vehiculo, fecha, cita.pk)
    if hora not in franjas_para_personal(fecha, cita.duracion_min, cita.pk):
        raise HoraOcupada()
    cita.fecha, cita.hora = fecha, hora
    cita.nota_taller = nota
    marcar_pospuesta(cita)
    _guardar_sin_choque(cita)
    return enviar_pospuesta(cita)


def confirmar_cita(cita):
    """El cliente aceptó la nueva fecha (o el taller la confirma): pospuesta → confirmada."""
    from .emails import enviar_confirmacion

    if cita.estado != Cita.Estado.POSPUESTA:
        raise CitaNoModificable("Solo se confirma una cita pospuesta.")
    cita.estado = Cita.Estado.CONFIRMADA
    cita.save(update_fields=["estado", "actualizada"])
    return enviar_confirmacion(cita)


def completar_cita(cita):
    _exigir_activa(cita)
    cita.estado = Cita.Estado.COMPLETADA
    cita.save(update_fields=["estado", "actualizada"])


def cancelar_cita_taller(cita, motivo=""):
    """El taller cancela la cita. Devuelve True si el correo al cliente salió."""
    from .emails import enviar_cancelada

    _exigir_activa(cita)
    cita.estado = Cita.Estado.CANCELADA
    if motivo:
        cita.nota_taller = motivo
    cita.save(update_fields=["estado", "nota_taller", "actualizada"])
    return enviar_cancelada(cita)
