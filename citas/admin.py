from django.contrib import admin, messages

from .emails import enviar_pospuesta
from .models import Cita, DiaNoLaborable
from .services import marcar_pospuesta


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "hora", "cliente", "vehiculo", "tipo", "estado")
    list_filter = ("estado", "tipo", "fecha")
    search_fields = (
        "cliente__email",
        "cliente__first_name",
        "cliente__last_name",
        "cliente__telefono",
        "vehiculo__marca",
        "vehiculo__modelo",
        "vehiculo__placa",
        "falla",
    )
    date_hierarchy = "fecha"
    list_select_related = ("cliente", "vehiculo")
    raw_id_fields = ("cliente", "vehiculo")
    readonly_fields = ("creada", "actualizada", "recordatorio_enviado")
    actions = ["marcar_completada", "marcar_cancelada"]

    @admin.action(description="Marcar como completadas", permissions=["change"])
    def marcar_completada(self, request, queryset):
        n = queryset.update(estado=Cita.Estado.COMPLETADA)
        self.message_user(request, f"{n} cita(s) marcada(s) como completadas.")

    @admin.action(description="Marcar como canceladas", permissions=["change"])
    def marcar_cancelada(self, request, queryset):
        n = queryset.update(estado=Cita.Estado.CANCELADA)
        self.message_user(request, f"{n} cita(s) canceladas.")

    def save_model(self, request, obj, form, change):
        """Si se cambia la fecha u hora de una cita activa, queda pospuesta y se avisa al cliente."""
        movida = change and bool({"fecha", "hora"} & set(form.changed_data))
        if movida:
            marcar_pospuesta(obj)
        super().save_model(request, obj, form, change)
        if movida and obj.es_activa:
            if enviar_pospuesta(obj):
                self.message_user(request, "Se avisó al cliente por correo.", messages.SUCCESS)
            else:
                self.message_user(
                    request,
                    "No se pudo enviar el correo al cliente. Avísale por WhatsApp.",
                    messages.WARNING,
                )


@admin.register(DiaNoLaborable)
class DiaNoLaborableAdmin(admin.ModelAdmin):
    list_display = ("fecha", "motivo")
    date_hierarchy = "fecha"
