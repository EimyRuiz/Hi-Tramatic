from django import forms

from cuentas.forms import limpiar_telefono

from .models import Pedido


class EntregaForm(forms.ModelForm):
    """Datos de entrega que el cliente completa en la pantalla de pago."""

    class Meta:
        model = Pedido
        fields = ("entrega", "direccion", "ciudad", "telefono", "notas")
        widgets = {
            "entrega": forms.RadioSelect,
            "notas": forms.Textarea(attrs={"rows": 2, "placeholder": "Ej.: placa o modelo del vehículo, horario para recoger…"}),
            "telefono": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel"}),
            "direccion": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "ciudad": forms.TextInput(attrs={"autocomplete": "address-level2"}),
        }
        labels = {"notas": "Notas (opcional)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["telefono"].required = True

    def clean_telefono(self):
        return limpiar_telefono(self.cleaned_data.get("telefono"))

    def clean(self):
        datos = super().clean()
        if datos.get("entrega") == Pedido.Entrega.DOMICILIO:
            for campo in ("direccion", "ciudad"):
                if not (datos.get(campo) or "").strip():
                    self.add_error(campo, "Escribe este dato para el envío.")
        else:
            datos["direccion"] = datos["ciudad"] = ""
        return datos
