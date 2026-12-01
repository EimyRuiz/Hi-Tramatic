from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from citas.emails import enviar_recordatorio
from citas.models import ESTADOS_ACTIVOS, Cita


class Command(BaseCommand):
    help = "Envía por correo el recordatorio de las citas de mañana. Programarlo una vez al día."

    def handle(self, *args, **opciones):
        manana = timezone.localdate() + timedelta(days=1)
        citas = list(
            Cita.objects.filter(
                fecha=manana, estado__in=ESTADOS_ACTIVOS, recordatorio_enviado=False
            ).select_related("cliente", "vehiculo")
        )
        enviados = 0
        for cita in citas:
            if enviar_recordatorio(cita):
                cita.recordatorio_enviado = True
                cita.save(update_fields=["recordatorio_enviado", "actualizada"])
                enviados += 1
        self.stdout.write(self.style.SUCCESS(f"Recordatorios enviados: {enviados} de {len(citas)}"))
