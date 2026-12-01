"""Asigna un rol del personal a una cuenta que ya existe.

    python manage.py asignar_rol correo@ejemplo.com administradora
    python manage.py asignar_rol correo@ejemplo.com supervisor
    python manage.py asignar_rol correo@ejemplo.com ninguno     # vuelve a ser cliente

El superadmin se crea con `python manage.py createsuperuser`.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from gestion.roles import NOMBRES, asignar_rol, rol_de


class Command(BaseCommand):
    help = "Asigna el rol Administradora o Supervisor (o ninguno) a una cuenta."

    def add_arguments(self, parser):
        parser.add_argument("correo")
        parser.add_argument("rol", choices=[*NOMBRES, "ninguno"])

    def handle(self, *args, correo, rol, **opciones):
        Usuario = get_user_model()
        try:
            usuario = Usuario.objects.get(email__iexact=correo.strip())
        except Usuario.DoesNotExist:
            raise CommandError(f"No existe una cuenta con el correo {correo}. Primero debe registrarse.")
        if usuario.is_superuser and rol != "ninguno":
            raise CommandError("Esa cuenta es superadmin: ya tiene todos los permisos.")
        asignar_rol(usuario, rol)
        texto = rol_de(usuario) or "cliente (sin acceso al panel)"
        self.stdout.write(self.style.SUCCESS(f"{usuario.email} ahora es: {texto}"))
