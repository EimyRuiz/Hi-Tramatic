import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from django.utils import timezone

from .models import Usuario, Vehiculo


def limpiar_telefono(valor):
    """Quita espacios, guiones y paréntesis y valida que parezca un teléfono."""
    limpio = re.sub(r"[\s\-()]", "", valor or "")
    if not re.fullmatch(r"\+?\d{7,15}", limpio):
        raise ValidationError("Escribe un número de celular válido (solo números).")
    return limpio


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class RegistroForm(UserCreationForm):
    acepta_datos = forms.BooleanField(
        label="Acepto el tratamiento de mis datos personales",
        error_messages={
            "required": "Debes aceptar la política de tratamiento de datos para crear tu cuenta."
        },
    )

    class Meta:
        model = Usuario
        fields = ("first_name", "last_name", "email", "telefono")
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellido",
            "email": "Correo electrónico",
            "telefono": "Celular",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ("first_name", "last_name", "telefono"):
            self.fields[nombre].required = True
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["telefono"].widget.attrs.update(inputmode="tel", autocomplete="tel")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Usuario.objects.filter(email__iexact=email).exists():
            raise ValidationError("Ya existe una cuenta con este correo. Intenta ingresar.")
        return email

    def clean_telefono(self):
        return limpiar_telefono(self.cleaned_data.get("telefono"))


class PerfilForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ("first_name", "last_name", "telefono", "direccion", "ciudad")
        labels = {"first_name": "Nombre", "last_name": "Apellido", "telefono": "Celular",
                  "direccion": "Dirección de envío (opcional)", "ciudad": "Ciudad (opcional)"}
        widgets = {
            "direccion": forms.TextInput(attrs={"autocomplete": "street-address", "placeholder": "Ej.: Calle 33 # 78-125, apto 301"}),
            "ciudad": forms.TextInput(attrs={"autocomplete": "address-level2", "placeholder": "Ej.: Medellín"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ("first_name", "last_name", "telefono"):
            self.fields[nombre].required = True

    def clean_telefono(self):
        return limpiar_telefono(self.cleaned_data.get("telefono"))


class VehiculoForm(forms.ModelForm):
    class Meta:
        model = Vehiculo
        fields = ("marca", "modelo", "anio", "placa")
        labels = {"placa": "Placa (opcional)"}

    def __init__(self, *args, usuario, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)
        self.fields["anio"].widget.attrs.update(min=1950, max=timezone.localdate().year + 1)

    def clean_marca(self):
        return " ".join(self.cleaned_data["marca"].split())

    def clean_modelo(self):
        return " ".join(self.cleaned_data["modelo"].split())

    def clean_placa(self):
        return re.sub(r"[\s\-]", "", self.cleaned_data.get("placa") or "").upper()

    def clean_anio(self):
        anio = self.cleaned_data["anio"]
        if not 1950 <= anio <= timezone.localdate().year + 1:
            raise ValidationError("Revisa el año del vehículo.")
        return anio

    def clean(self):
        datos = super().clean()
        repetido = Vehiculo.objects.filter(
            usuario=self.usuario,
            marca__iexact=datos.get("marca", ""),
            modelo__iexact=datos.get("modelo", ""),
            anio=datos.get("anio"),
        ).exclude(pk=self.instance.pk)
        if repetido.exists():
            raise ValidationError("Ya tienes registrado este vehículo.")
        return datos

    def save(self, commit=True):
        self.instance.usuario = self.usuario
        return super().save(commit)
