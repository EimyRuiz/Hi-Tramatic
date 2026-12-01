from datetime import timedelta

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from . import disponibilidad as disp
from .models import Cita
from .services import fecha_cerrada, franjas_disponibles


class FechaHoraForm(forms.Form):
    """Fecha y hora de una cita. La hora se rellena desde la web según la fecha."""

    fecha = forms.DateField(
        label="Fecha",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    hora = forms.TimeField(
        label="Hora",
        input_formats=["%H:%M"],
        widget=forms.Select(choices=[("", "Elige primero la fecha")]),
        error_messages={"required": "Elige una hora disponible."},
    )

    def __init__(self, *args, duracion=None, cita_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        cfg = settings.CITAS
        self.duracion = duracion or cfg["DURACION_MIN"]
        self.cita_id = cita_id
        hoy = timezone.localdate()
        self.fields["fecha"].widget.attrs.update(
            min=(hoy + timedelta(days=cfg["MIN_DIAS_ANTICIPACION"])).isoformat(),
            max=(hoy + timedelta(days=cfg["MAX_DIAS_ANTICIPACION"])).isoformat(),
        )

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        cfg = settings.CITAS
        if not disp.fecha_reservable(
            fecha, timezone.localdate(), cfg["MIN_DIAS_ANTICIPACION"], cfg["MAX_DIAS_ANTICIPACION"]
        ):
            raise ValidationError(
                "Las citas se agendan a partir de mañana y hasta con "
                f"{cfg['MAX_DIAS_ANTICIPACION']} días de anticipación."
            )
        if fecha_cerrada(fecha):
            raise ValidationError("Ese día el taller está cerrado. Elige otra fecha.")
        return fecha

    def clean(self):
        datos = super().clean()
        fecha, hora = datos.get("fecha"), datos.get("hora")
        if fecha and hora and hora not in franjas_disponibles(fecha, self.duracion, self.cita_id):
            self.add_error("hora", "Esa hora ya no está disponible. Elige otra.")
        return datos


class CitaForm(FechaHoraForm):
    tipo = forms.ChoiceField(
        label="Tipo de cita", choices=Cita.Tipo.choices, initial=Cita.Tipo.DIAGNOSTICO,
        widget=forms.RadioSelect,
    )
    marca = forms.CharField(label="Marca", max_length=40,
                            widget=forms.TextInput(attrs={"placeholder": "Ej.: Chevrolet", "autocomplete": "off"}))
    modelo = forms.CharField(label="Modelo / referencia", max_length=60,
                             widget=forms.TextInput(attrs={"placeholder": "Ej.: Cruze", "autocomplete": "off"}))
    anio = forms.IntegerField(label="Año", min_value=1950,
                              widget=forms.NumberInput(attrs={"placeholder": "Ej.: 2015", "inputmode": "numeric"}))
    falla = forms.CharField(
        label="¿Qué falla presenta?",
        max_length=1000,
        widget=forms.Textarea(attrs={
            "rows": 4,
            "placeholder": "Cuéntanos qué notas: golpes al cambiar, se patina, luz de alerta, ruido, desde cuándo pasa…",
        }),
    )

    field_order = ["tipo", "marca", "modelo", "anio", "falla", "fecha", "hora"]

    def clean_marca(self):
        return " ".join(self.cleaned_data["marca"].split())

    def clean_modelo(self):
        return " ".join(self.cleaned_data["modelo"].split())

    def clean_anio(self):
        anio = self.cleaned_data["anio"]
        if anio > timezone.localdate().year + 1:
            raise ValidationError("Revisa el año del vehículo.")
        return anio


class ReprogramarForm(FechaHoraForm):
    pass


class PosponerForm(forms.Form):
    """El personal mueve una cita: puede usar hoy y cualquier fecha futura, respetando horario y cupo."""

    fecha = forms.DateField(label="Nueva fecha", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    hora = forms.TimeField(
        label="Nueva hora",
        input_formats=["%H:%M"],
        widget=forms.Select(choices=[("", "Elige primero la fecha")]),
        error_messages={"required": "Elige una hora disponible."},
    )
    nota = forms.CharField(
        label="Mensaje para el cliente (opcional)",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Ej.: no llegó el repuesto a tiempo."}),
        help_text="Se incluye en el correo y el cliente lo ve en su cuenta.",
    )

    def __init__(self, *args, cita, **kwargs):
        super().__init__(*args, **kwargs)
        self.cita = cita
        self.fields["fecha"].widget.attrs["min"] = timezone.localdate().isoformat()

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha < timezone.localdate():
            raise ValidationError("Elige hoy o una fecha futura.")
        if fecha_cerrada(fecha):
            raise ValidationError("Ese día el taller está cerrado. Elige otra fecha.")
        return fecha

    def clean(self):
        from .services import franjas_para_personal

        datos = super().clean()
        fecha, hora = datos.get("fecha"), datos.get("hora")
        if fecha and hora:
            if (fecha, hora) == (self.cita.fecha, self.cita.hora):
                self.add_error("hora", "Es la misma fecha y hora que ya tiene la cita.")
            elif hora not in franjas_para_personal(fecha, self.cita.duracion_min, self.cita.pk):
                self.add_error("hora", "Esa hora no está disponible (sin cupo, fuera del horario o ya pasó).")
        return datos
