"""Cancela los pedidos sin pagar cuyo plazo venció y libera su stock.

Prográmalo cada minuto con cron:
    * * * * *  cd /ruta/al/proyecto && venv/bin/python manage.py cancelar_pedidos_vencidos
"""
from django.core.management.base import BaseCommand

from tienda.vencimientos import cancelar_vencidos


class Command(BaseCommand):
    help = "Cancela los pedidos pendientes de pago que vencieron y devuelve su stock."

    def handle(self, *args, **opciones):
        n = cancelar_vencidos()
        if n or opciones["verbosity"] > 1:
            self.stdout.write(f"Pedidos vencidos cancelados: {n}")
