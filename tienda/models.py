from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

IVA_GENERAL = 19
IVA_CHOICES = [(19, "19 %"), (5, "5 %"), (0, "Exento (0 %)")]


def calcular_iva(base, porcentaje):
    """IVA en pesos enteros, redondeado al peso más cercano."""
    valor = Decimal(base) * Decimal(porcentaje) / Decimal(100)
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def base_desde_total(total, porcentaje):
    """Precio con IVA incluido -> base sin IVA (para quien escribe el precio de venta)."""
    base = Decimal(total) * 100 / (100 + Decimal(porcentaje))
    return int(base.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    descripcion = models.CharField("descripción", max_length=220, blank=True)
    orden = models.PositiveSmallIntegerField(default=0, help_text="Las de menor número salen primero.")
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name = "categoría"
        verbose_name_plural = "categorías"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("tienda:catalogo") + f"?categoria={self.slug}"

    def __str__(self):
        return self.nombre


class ProductoQuerySet(models.QuerySet):
    def visibles(self):
        return self.filter(activo=True, categoria__activa=True)


class Producto(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    nombre = models.CharField(max_length=140)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    referencia = models.CharField(
        "referencia / código", max_length=60, blank=True, help_text="Código interno o del fabricante."
    )
    marca = models.CharField("marca del repuesto", max_length=60, blank=True)
    compatibilidad = models.CharField(
        max_length=255,
        blank=True,
        help_text="Cajas o vehículos compatibles. Ej.: 6T30 / 6T40 · Chevrolet Cruze, Sonic.",
    )
    descripcion = models.TextField("descripción", blank=True)
    precio_base = models.PositiveIntegerField(
        "precio base sin IVA (COP)",
        null=True,
        blank=True,
        help_text="Sin puntos. Déjalo vacío para mostrar «Precio a consultar».",
    )
    iva_porcentaje = models.PositiveSmallIntegerField("IVA", choices=IVA_CHOICES, default=IVA_GENERAL)
    iva = models.PositiveIntegerField(
        "IVA por unidad (COP)", null=True, blank=True, editable=False,
        help_text="Se guarda junto a la base para que base + IVA dé exacto el precio de venta.",
    )
    stock = models.PositiveIntegerField("unidades disponibles", default=0)
    stock_minimo = models.PositiveIntegerField(
        "alerta de stock bajo", default=2, help_text="Avisa en el panel cuando queden estas unidades o menos."
    )
    imagen = models.ImageField(upload_to="productos/", blank=True)
    destacado = models.BooleanField(default=False, help_text="Aparece primero en la tienda.")
    activo = models.BooleanField("visible en la tienda", default=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    objects = ProductoQuerySet.as_manager()

    class Meta:
        ordering = ["-destacado", "nombre"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.nombre} {self.referencia}")[:150] or "producto"
            slug, n = base, 2
            while Producto.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        if self.precio_base is None:
            self.iva = None
        elif self.iva is None:
            # Quien solo dio la base (datos de ejemplo, pruebas): IVA calculado sobre la base.
            self.iva = calcular_iva(self.precio_base, self.iva_porcentaje)
        super().save(*args, **kwargs)

    def fijar_precio(self, total, porcentaje):
        """El personal escribe el precio de venta con IVA incluido.

        base = total / (1 + IVA) redondeado; IVA = total - base. Así base + IVA es
        siempre exactamente el precio de venta (con base × % no siempre cuadra en pesos
        enteros: por ejemplo, $1.300 no lo da ninguna base con 19 %).
        """
        self.iva_porcentaje = porcentaje
        if total is None:
            self.precio_base = self.iva = None
        else:
            self.precio_base = base_desde_total(total, porcentaje)
            self.iva = total - self.precio_base

    def get_absolute_url(self):
        return reverse("tienda:producto", args=[self.slug])

    @property
    def precio(self):
        """Precio de venta de una unidad, con IVA incluido (el que ve el cliente)."""
        return None if self.precio_base is None else self.precio_base + self.iva

    @property
    def se_vende_en_linea(self):
        """Tiene precio y unidades: se puede agregar al carrito."""
        return self.precio_base is not None and self.stock > 0

    @property
    def stock_bajo(self):
        return self.stock <= self.stock_minimo

    def __str__(self):
        return self.nombre


class Pedido(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente de pago"
        PAGADO = "pagado", "Pagado"
        PREPARANDO = "preparando", "En preparación"
        LISTO = "listo", "Listo para recoger"
        ENVIADO = "enviado", "Enviado"
        ENTREGADO = "entregado", "Entregado"
        CANCELADO = "cancelado", "Cancelado"

    class Canal(models.TextChoices):
        WEB = "web", "Web"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Entrega(models.TextChoices):
        TALLER = "taller", "Recoger en el taller"
        DOMICILIO = "domicilio", "Envío a domicilio"

    class Pago(models.TextChoices):
        TRANSFERENCIA = "transferencia", "Transferencia bancaria"
        TALLER = "taller", "Pago en el taller"

    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pedidos"
    )
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    canal = models.CharField(
        "cómo se hizo", max_length=20, choices=Canal.choices, default=Canal.WEB, db_index=True
    )
    entrega = models.CharField(max_length=20, choices=Entrega.choices, default=Entrega.TALLER)
    metodo_pago = models.CharField(
        "forma de pago", max_length=20, choices=Pago.choices, default=Pago.TRANSFERENCIA
    )
    telefono = models.CharField("celular de contacto", max_length=20, blank=True)
    direccion = models.CharField("dirección de envío", max_length=200, blank=True)
    ciudad = models.CharField(max_length=80, blank=True)
    notas = models.TextField("notas del cliente", blank=True)
    nota_taller = models.TextField(
        "nota del taller", blank=True, help_text="La ve el cliente (motivo de un rechazo, datos de entrega, etc.)."
    )

    # Valores en pesos. total = subtotal + iva
    subtotal = models.PositiveIntegerField("subtotal sin IVA (COP)", default=0)
    iva = models.PositiveIntegerField("IVA (COP)", default=0)
    total = models.PositiveIntegerField("total con IVA (COP)", default=0)

    # Vencimiento de un pedido sin pagar (ver tienda/vencimientos.py)
    vence_en = models.DateTimeField("vence", null=True, blank=True, db_index=True)
    pago_reportado_en = models.DateTimeField(
        "el cliente dice que pagó", null=True, blank=True,
        help_text="Mientras tenga valor, el pedido no vence: falta confirmar o rechazar el pago.",
    )
    pagado_en = models.DateTimeField("pago confirmado", null=True, blank=True)
    vencido = models.BooleanField("se canceló por vencimiento", default=False)
    devuelto_al_carrito = models.BooleanField(default=False)

    transportadora = models.CharField(max_length=60, blank=True, default="TCC")
    guia = models.CharField("número de guía", max_length=60, blank=True)

    creado = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creado"]

    @property
    def numero(self):
        return self.pk

    @property
    def codigo(self):
        return f"#{self.pk}" if self.pk else "#nuevo"

    @property
    def unidades(self):
        return sum(i.cantidad for i in self.items.all())

    @property
    def pago_en_revision(self):
        return self.estado == self.Estado.PENDIENTE and self.pago_reportado_en is not None

    @property
    def estado_texto(self):
        if self.pago_en_revision:
            return "Pago en revisión"
        if self.estado == self.Estado.CANCELADO and self.vencido:
            return "Cancelado (venció el tiempo de pago)"
        return self.get_estado_display()

    @property
    def esta_pagado(self):
        return self.pagado_en is not None and self.estado != self.Estado.CANCELADO

    @property
    def puede_reportar_pago(self):
        return (
            self.estado == self.Estado.PENDIENTE
            and self.pago_reportado_en is None
            and (self.vence_en is None or self.vence_en > timezone.now())
        )

    def get_absolute_url(self):
        return reverse("cuentas:pedido", args=[self.pk])

    def __str__(self):
        return f"Pedido {self.codigo} · {self.cliente}"


class PedidoItem(models.Model):
    """Copia del producto al momento de comprar: si luego cambia el precio, el pedido no cambia."""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(
        Producto, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    nombre = models.CharField(max_length=140)
    referencia = models.CharField(max_length=60, blank=True)
    precio_base_unitario = models.PositiveIntegerField("base unitaria", default=0)
    iva_porcentaje = models.PositiveSmallIntegerField(default=IVA_GENERAL)
    iva_unitario = models.PositiveIntegerField(default=0)
    precio_unitario = models.PositiveIntegerField("precio unitario con IVA")
    cantidad = models.PositiveIntegerField()

    class Meta:
        verbose_name = "producto del pedido"
        verbose_name_plural = "productos del pedido"

    @property
    def subtotal_base(self):
        return self.precio_base_unitario * self.cantidad

    @property
    def subtotal_iva(self):
        return self.iva_unitario * self.cantidad

    @property
    def subtotal(self):
        return self.precio_unitario * self.cantidad

    def __str__(self):
        return f"{self.cantidad} × {self.nombre}"


class Compatibilidad(models.Model):
    """Un vehículo (o rango de años) en el que sirve el producto."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="compatibles")
    marca = models.CharField(max_length=40)
    modelo = models.CharField(max_length=60, blank=True, help_text="Vacío = todos los modelos de la marca.")
    anio_desde = models.PositiveSmallIntegerField("desde (año)", null=True, blank=True)
    anio_hasta = models.PositiveSmallIntegerField("hasta (año)", null=True, blank=True)
    caja = models.CharField("caja / transmisión", max_length=40, blank=True, help_text="Ej.: 6T40, A4CF1, JF011E.")

    class Meta:
        ordering = ["marca", "modelo", "anio_desde"]
        verbose_name = "vehículo compatible"
        verbose_name_plural = "vehículos compatibles"

    @property
    def anios(self):
        if self.anio_desde and self.anio_hasta:
            return str(self.anio_desde) if self.anio_desde == self.anio_hasta else f"{self.anio_desde}–{self.anio_hasta}"
        if self.anio_desde:
            return f"{self.anio_desde} en adelante"
        if self.anio_hasta:
            return f"hasta {self.anio_hasta}"
        return ""

    def __str__(self):
        partes = [self.marca, self.modelo, self.anios, f"({self.caja})" if self.caja else ""]
        return " ".join(p for p in partes if p)


class ProductoFoto(models.Model):
    """Fotos adicionales. La principal sigue siendo Producto.imagen."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="fotos")
    imagen = models.ImageField(upload_to="productos/")
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "pk"]
        verbose_name = "foto"
        verbose_name_plural = "fotos"


class MovimientoInventario(models.Model):
    """Historial de cada cambio de stock: ventas, cancelaciones y ajustes del personal."""

    class Motivo(models.TextChoices):
        INICIAL = "inicial", "Stock inicial"
        VENTA = "venta", "Reservado por un pedido"
        CANCELACION = "cancelacion", "Devuelto por cancelación"
        ENTRADA = "entrada", "Entrada de mercancía"
        SALIDA = "salida", "Salida / corrección"

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="movimientos")
    cantidad = models.IntegerField(help_text="Positivo suma, negativo resta.")
    stock_resultante = models.PositiveIntegerField()
    motivo = models.CharField(max_length=20, choices=Motivo.choices)
    pedido = models.ForeignKey(Pedido, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    nota = models.CharField(max_length=200, blank=True)
    creado = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-creado", "-pk"]
        verbose_name = "movimiento de inventario"
        verbose_name_plural = "movimientos de inventario"

    def __str__(self):
        return f"{self.producto} {self.cantidad:+d} ({self.get_motivo_display()})"
