from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def _crear(self, email, password, **extra):
        if not email:
            raise ValueError("El correo electrónico es obligatorio.")
        email = self.normalize_email(email).strip().lower()
        usuario = self.model(email=email, **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._crear(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        if extra.get("is_staff") is not True:
            raise ValueError("Un superusuario debe tener is_staff=True.")
        if extra.get("is_superuser") is not True:
            raise ValueError("Un superusuario debe tener is_superuser=True.")
        return self._crear(email, password, **extra)


class Usuario(AbstractUser):
    """Cliente o personal del taller. Ingresa con su correo, sin nombre de usuario."""

    username = None
    email = models.EmailField("correo electrónico", unique=True)
    telefono = models.CharField("celular", max_length=20, blank=True)
    # Se llenan solos con el último pedido a domicilio (y el cliente los puede editar en su perfil).
    direccion = models.CharField("dirección de envío", max_length=200, blank=True)
    ciudad = models.CharField(max_length=80, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    objects = UsuarioManager()

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    @property
    def nombre_completo(self):
        return f"{self.first_name} {self.last_name}".strip() or self.email

    def __str__(self):
        return self.nombre_completo


class Vehiculo(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vehiculos"
    )
    marca = models.CharField(max_length=40)
    modelo = models.CharField("modelo / referencia", max_length=60)
    anio = models.PositiveSmallIntegerField("año")
    placa = models.CharField(max_length=10, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "marca", "modelo", "anio"],
                name="vehiculo_unico_por_usuario",
            )
        ]

    def __str__(self):
        return f"{self.marca} {self.modelo} {self.anio}"
