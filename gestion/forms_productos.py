import re

from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from tienda.models import (
    IVA_GENERAL, Categoria, Compatibilidad, MovimientoInventario, Producto, ProductoFoto,
)
from tienda.templatetags.tienda_extras import pesos

MAX_FOTO_MB = 5
FORMATOS_FOTO = {"JPEG", "PNG", "WEBP"}
MAX_FOTOS = 6


def validar_foto(archivo):
    if not archivo:
        return archivo
    if archivo.size > MAX_FOTO_MB * 1024 * 1024:
        raise ValidationError(f"La foto pesa más de {MAX_FOTO_MB} MB. Redúcela e inténtalo de nuevo.")
    formato = getattr(getattr(archivo, "image", None), "format", None)
    if formato and formato.upper() not in FORMATOS_FOTO:
        raise ValidationError("Usa una foto JPG, PNG o WEBP.")
    return archivo


def leer_pesos(valor):
    """«95.000», «$ 95000», «95,000» -> 95000. Vacío -> None."""
    limpio = re.sub(r"[^\d]", "", str(valor or ""))
    return int(limpio) if limpio else None


class ProductoForm(forms.ModelForm):
    precio_venta = forms.CharField(
        label="Precio de venta con IVA (COP)",
        required=False,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "Ej.: 95.000", "data-precio": ""}),
        help_text="El que paga el cliente. Déjalo vacío para mostrar «Precio a consultar».",
    )
    stock_inicial = forms.IntegerField(
        label="Unidades disponibles", min_value=0, initial=0,
        help_text="Después, el stock se cambia con «Ajustar stock» para que quede en el historial.",
    )

    class Meta:
        model = Producto
        fields = (
            "categoria", "nombre", "referencia", "marca", "descripcion", "compatibilidad",
            "precio_venta", "iva_porcentaje", "stock_inicial", "stock_minimo", "imagen", "destacado", "activo",
        )
        labels = {"compatibilidad": "Notas de compatibilidad", "imagen": "Foto principal"}
        help_texts = {"compatibilidad": "Texto libre que ve el cliente. Los vehículos exactos van en la tabla de abajo."}
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "iva_porcentaje": forms.Select(attrs={"data-iva": ""}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.order_by("-activa", "orden", "nombre")
        if self.instance.pk:
            del self.fields["stock_inicial"]  # el stock de un producto existente no se edita aquí
            if self.instance.precio is not None:
                self.initial["precio_venta"] = f"{self.instance.precio:,}".replace(",", ".")
        else:
            self.initial.setdefault("iva_porcentaje", IVA_GENERAL)

    def clean_precio_venta(self):
        valor = leer_pesos(self.cleaned_data.get("precio_venta"))
        if valor is not None and valor < 100:
            raise ValidationError("Revisa el precio: escribe el valor en pesos, por ejemplo 95.000.")
        return valor

    def clean_imagen(self):
        return validar_foto(self.cleaned_data.get("imagen"))

    def clean_referencia(self):
        ref = (self.cleaned_data.get("referencia") or "").strip()
        if ref and Producto.objects.filter(referencia__iexact=ref).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Ya hay otro producto con esa referencia.")
        return ref

    def save(self, commit=True):
        producto = super().save(commit=False)
        producto.fijar_precio(self.cleaned_data.get("precio_venta"), producto.iva_porcentaje)
        if "stock_inicial" in self.fields:
            producto.stock = self.cleaned_data["stock_inicial"]
        if commit:
            producto.save()
        return producto

    def resumen_precio(self):
        p = self.instance
        if p.precio_base is None:
            return ""
        return f"Base {pesos(p.precio_base)} + IVA {pesos(p.iva)} = {pesos(p.precio)}"


class CompatibilidadForm(forms.ModelForm):
    class Meta:
        model = Compatibilidad
        fields = ("marca", "modelo", "anio_desde", "anio_hasta", "caja")
        widgets = {
            "anio_desde": forms.NumberInput(attrs={"min": 1950, "max": 2100, "placeholder": "Año"}),
            "anio_hasta": forms.NumberInput(attrs={"min": 1950, "max": 2100, "placeholder": "Año"}),
            "marca": forms.TextInput(attrs={"placeholder": "Chevrolet"}),
            "modelo": forms.TextInput(attrs={"placeholder": "Cruze"}),
            "caja": forms.TextInput(attrs={"placeholder": "6T40"}),
        }

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("anio_desde"), datos.get("anio_hasta")
        if desde and hasta and desde > hasta:
            self.add_error("anio_hasta", "Debe ser igual o posterior al año «desde».")
        for campo in ("marca", "modelo", "caja"):
            if datos.get(campo):
                datos[campo] = " ".join(datos[campo].split())
        return datos


CompatibilidadFormSet = inlineformset_factory(
    Producto, Compatibilidad, form=CompatibilidadForm, extra=3, can_delete=True,
)


class FotoForm(forms.ModelForm):
    class Meta:
        model = ProductoFoto
        fields = ("imagen", "orden")
        labels = {"imagen": "Foto"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["orden"].required = False

    def has_changed(self):
        # Una fila nueva sin foto se ignora, aunque traiga (o no) el número de orden.
        if not self.instance.pk and not self.files.get(self.add_prefix("imagen")):
            return False
        return super().has_changed()

    def clean_orden(self):
        return self.cleaned_data.get("orden") or 0

    def clean_imagen(self):
        return validar_foto(self.cleaned_data.get("imagen"))


FotoFormSet = inlineformset_factory(
    Producto, ProductoFoto, form=FotoForm, extra=2, max_num=MAX_FOTOS, validate_max=True, can_delete=True,
)


class AjusteStockForm(forms.Form):
    tipo = forms.ChoiceField(
        label="Tipo",
        choices=[
            (MovimientoInventario.Motivo.ENTRADA, "Entrada de mercancía (suma)"),
            (MovimientoInventario.Motivo.SALIDA, "Salida o corrección (resta)"),
        ],
        widget=forms.RadioSelect,
        initial=MovimientoInventario.Motivo.ENTRADA,
    )
    cantidad = forms.IntegerField(label="Unidades", min_value=1, max_value=100000)
    nota = forms.CharField(
        label="Nota (opcional)", required=False, max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "Ej.: llegó pedido del proveedor, conteo físico…"}),
    )


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ("nombre", "descripcion", "orden", "activa")
        labels = {"activa": "Visible en la tienda"}
