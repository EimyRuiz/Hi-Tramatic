from datetime import datetime

from django.conf import settings
from django.db import models
from django.utils import timezone

from .disponibilidad import formato_hora, puede_modificar


class DiaNoLaborable(models.Model):
    """Festivos u otros días en que el taller no atiende (no aparecen en la web)."""

    fecha = models.DateField(unique=True)
    motivo = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["fecha"]
        verbose_name = "día no laborable"
        verbose_name_plural = "días no laborables"

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y} {self.motivo}".strip()


class Cita(models.Model):
    class Tipo(models.TextChoices):
        DIAGNOSTICO = "diagnostico", "Diagnóstico"
        REVISION = "revision", "Revisión"

    class Estado(models.TextChoices):
        CONFIRMADA = "confirmada", "Confirmada"
        POSPUESTA = "pospuesta", "Pospuesta"
        CANCELADA = "cancelada", "Cancelada"
        COMPLETADA = "completada", "Completada"

    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="citas"
    )
    vehiculo = models.ForeignKey(
        "cuentas.Vehiculo", on_delete=models.PROTECT, related_name="citas"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.DIAGNOSTICO)
    fecha = models.DateField(db_index=True)
    hora = models.TimeField()
    duracion_min = models.PositiveSmallIntegerField(
        "duración", default=30, choices=[(30, "30 minutos"), (60, "1 hora")]
    )
    falla = models.TextField("falla que presenta")
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.CONFIRMADA)
    nota_taller = models.TextField(
        "nota del taller",
        blank=True,
        help_text="La ve el cliente (por ejemplo, el motivo de una posposición).",
    )
    recordatorio_enviado = models.BooleanField(default=False)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fecha", "hora"]
        constraints = [
            # Candado en la base de datos: dos citas activas nunca comparten fecha y hora,
            # aunque dos clientes envíen el formulario al mismo tiempo.
            models.UniqueConstraint(
                fields=["fecha", "hora"],
                condition=models.Q(estado__in=["confirmada", "pospuesta"]),
                name="cita_activa_unica_por_franja",
                violation_error_message="Ya hay otra cita activa en esa fecha y hora.",
            ),
            # Un vehículo no puede tener dos citas activas el mismo día.
            models.UniqueConstraint(
                fields=["vehiculo", "fecha"],
                condition=models.Q(estado__in=["confirmada", "pospuesta"]),
                name="cita_activa_unica_por_vehiculo_y_dia",
                violation_error_message="Este vehículo ya tiene otra cita activa ese día.",
            ),
        ]

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y} {self.hora:%H:%M} · {self.cliente}"

    @property
    def inicio(self):
        return timezone.make_aware(datetime.combine(self.fecha, self.hora))

    @property
    def hora_texto(self):
        return formato_hora(self.hora)

    @property
    def es_activa(self):
        return self.estado in ESTADOS_ACTIVOS

    def cliente_puede_modificar(self, ahora=None):
        """El cliente puede cancelar/reprogramar hasta N horas antes."""
        ahora = ahora or timezone.now()
        return self.es_activa and puede_modificar(
            self.inicio, ahora, settings.CITAS["HORAS_LIMITE_CAMBIO"]
        )


# Estados que ocupan cupo en la agenda.
ESTADOS_ACTIVOS = (Cita.Estado.CONFIRMADA, Cita.Estado.POSPUESTA)
