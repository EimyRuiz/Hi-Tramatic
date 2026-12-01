from django.contrib import admin, messages
from django.utils.html import format_html

from . import inventario
from .emails import enviar_cambio_estado
from .models import Categoria, Pedido, PedidoItem, Producto
from .services import CambioNoPermitido, cambiar_estado, confirmar_pago, rechazar_pago
from .templatetags.tienda_extras import pesos


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "orden", "activa", "productos")
    list_editable = ("orden", "activa")
    prepopulated_fields = {"slug": ("nombre",)}

    @admin.display(description="productos")
    def productos(self, obj):
        return obj.productos.count()


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = (
        "miniatura", "nombre", "referencia", "categoria", "precio_cop", "stock", "activo", "destacado",
    )
    list_display_links = ("miniatura", "nombre")
    # El stock no se edita aquí: se cambia con «Ajustar stock» en el panel, para no pisar ventas.
    list_editable = ("activo", "destacado")
    list_filter = ("categoria", "activo", "destacado", "marca")
    search_fields = ("nombre", "referencia", "marca", "compatibilidad")
    list_select_related = ("categoria",)
    prepopulated_fields = {"slug": ("nombre",)}
    # El precio se escribe en el panel (/gestion/productos/) con IVA incluido.
    readonly_fields = ("precio_base", "iva_porcentaje", "iva", "precio_cop", "creado", "actualizado")
    fieldsets = (
        (None, {"fields": ("categoria", "nombre", "slug", "imagen")}),
        ("Detalle", {"fields": ("referencia", "marca", "compatibilidad", "descripcion")}),
        ("Venta", {"fields": ("precio_base", "iva_porcentaje", "iva", "precio_cop", "stock", "stock_minimo", "activo", "destacado")}),
        ("Fechas", {"fields": ("creado", "actualizado"), "classes": ("collapse",)}),
    )

    def get_readonly_fields(self, request, obj=None):
        campos = super().get_readonly_fields(request, obj)
        return (*campos, "stock") if obj else campos

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            inventario.registrar_inicial(obj, request.user)

    @admin.display(description="")
    def miniatura(self, obj):
        if obj.imagen:
            return format_html('<img src="{}" style="width:44px;height:44px;object-fit:cover;border-radius:6px">', obj.imagen.url)
        return "—"

    @admin.display(description="precio con IVA")
    def precio_cop(self, obj):
        return pesos(obj.precio) if obj.precio is not None else "A consultar"


class PedidoItemInline(admin.TabularInline):
    model = PedidoItem
    extra = 0
    can_delete = False
    fields = ("nombre", "referencia", "cantidad", "precio_base_unitario", "iva_unitario", "precio_unitario", "subtotal_cop")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="subtotal")
    def subtotal_cop(self, obj):
        return pesos(obj.subtotal)


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "creado", "cliente", "canal", "total_cop", "estado_texto", "guia")
    list_filter = ("estado", "canal", "entrega", "creado")
    search_fields = ("id", "cliente__email", "cliente__first_name", "cliente__last_name", "telefono", "guia")
    date_hierarchy = "creado"
    list_select_related = ("cliente",)
    inlines = [PedidoItemInline]
    actions = ["accion_confirmar_pago", "accion_rechazar_pago"]
    readonly_fields = (
        "codigo", "cliente", "canal", "subtotal_cop", "iva_cop", "total_cop", "vence_en",
        "pago_reportado_en", "pagado_en", "vencido", "creado", "actualizado",
    )
    fieldsets = (
        (None, {"fields": ("codigo", "cliente", "canal", "estado", "nota_taller")}),
        ("Pago", {"fields": ("vence_en", "pago_reportado_en", "pagado_en", "vencido")}),
        ("Entrega", {"fields": ("entrega", "direccion", "ciudad", "telefono", "transportadora", "guia", "notas")}),
        ("Totales", {"fields": ("subtotal_cop", "iva_cop", "total_cop", "creado", "actualizado")}),
    )

    def has_add_permission(self, request):
        return False  # los pedidos los crea el cliente desde la tienda

    @admin.display(description="estado")
    def estado_texto(self, obj):
        return obj.estado_texto

    @admin.display(description="subtotal sin IVA")
    def subtotal_cop(self, obj):
        return pesos(obj.subtotal)

    @admin.display(description="IVA")
    def iva_cop(self, obj):
        return pesos(obj.iva)

    @admin.display(description="total", ordering="total")
    def total_cop(self, obj):
        return pesos(obj.total)

    def save_model(self, request, obj, form, change):
        """El estado no se guarda directo: pasa por los servicios (stock, plazos, validaciones)."""
        nuevo = obj.estado
        anterior = form.initial.get("estado", nuevo)
        obj.estado = anterior
        super().save_model(request, obj, form, change)
        if nuevo == anterior:
            return
        try:
            pedido = cambiar_estado(obj, nuevo, guia=obj.guia, transportadora=obj.transportadora)
        except CambioNoPermitido as e:
            self.message_user(request, f"No se cambió el estado: {e}", messages.ERROR)
            return
        if nuevo == Pedido.Estado.CANCELADO:
            self.message_user(request, "El pedido se canceló y sus unidades volvieron al inventario.")
        if enviar_cambio_estado(pedido):
            self.message_user(request, "Se avisó al cliente por correo del nuevo estado.")

    @admin.action(description="Confirmar pago (pasa a «Pagado»)", permissions=["change"])
    def accion_confirmar_pago(self, request, queryset):
        ok = 0
        for pedido in queryset:
            try:
                enviar_cambio_estado(confirmar_pago(pedido))
                ok += 1
            except CambioNoPermitido as e:
                self.message_user(request, f"{pedido.codigo}: {e}", messages.WARNING)
        if ok:
            self.message_user(request, f"{ok} pedido(s) marcados como pagados.")

    @admin.action(description="Rechazar pago reportado (vuelve a esperar el pago)", permissions=["change"])
    def accion_rechazar_pago(self, request, queryset):
        ok = 0
        for pedido in queryset:
            try:
                enviar_cambio_estado(rechazar_pago(pedido, "No encontramos tu pago. Revisa los datos e inténtalo de nuevo."))
                ok += 1
            except CambioNoPermitido as e:
                self.message_user(request, f"{pedido.codigo}: {e}", messages.WARNING)
        if ok:
            self.message_user(request, f"{ok} pago(s) rechazados.")
