"""Configuración de HI-TRAMATIC.

Todo lo que cambia entre tu computador y el servidor se lee de variables de
entorno (ver .env.example). Sin variables, el proyecto arranca en modo
desarrollo con SQLite.
"""
import os
import sys
from datetime import time
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(nombre, defecto=""):
    return os.environ.get(nombre, defecto)


# --------------------------------------------------------------------------
# Básico y seguridad
# --------------------------------------------------------------------------
DEBUG = env("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = env("DJANGO_SECRET_KEY", "inseguro-solo-para-desarrollo")
if not DEBUG and SECRET_KEY.startswith("inseguro"):
    raise ImproperlyConfigured("Define DJANGO_SECRET_KEY antes de usar DEBUG=0.")

ALLOWED_HOSTS = [
    h.strip()
    for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in env("DJANGO_CSRF_TRUSTED_ORIGINS").split(",") if o.strip()
]
# Ruta del panel de administración de Django. Cámbiala en producción.
ADMIN_URL = env("DJANGO_ADMIN_URL", "admin/").strip("/") + "/"

if not DEBUG:
    SECURE_SSL_REDIRECT = env("DJANGO_SSL_REDIRECT", "1") == "1"
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env("DJANGO_HSTS_SECONDS", "0"))
    # Nginx debe enviar X-Forwarded-Proto (ver README).
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --------------------------------------------------------------------------
# Aplicaciones
# --------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "cuentas",
    "citas",
    "tienda",
    "gestion",  # siempre de último (ver gestion/apps.py)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "tienda.middleware.PedidosVencidosMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.taller",
                "core.context_processors.modal_cuentas",
                "tienda.context_processors.carrito",
                "gestion.context_processors.gestion",
            ],
            # {% icono %} y {% foto %} en todas las plantillas, sin {% load %}
            "builtins": ["core.templatetags.ui"],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --------------------------------------------------------------------------
# Base de datos: PostgreSQL si defines DB_NAME, SQLite si no
# --------------------------------------------------------------------------
if env("DB_NAME"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", "localhost"),
            "PORT": env("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# --------------------------------------------------------------------------
# Usuarios
# --------------------------------------------------------------------------
AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "cuentas:login"
LOGIN_REDIRECT_URL = "cuentas:panel"
LOGOUT_REDIRECT_URL = "core:inicio"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Cifrado de contraseñas. PBKDF2 (el de Django por defecto) tardaba unos 4 s por ingreso en
# equipos lentos. Argon2 es el que recomienda Django: igual de seguro y mucho más rápido.
# Necesita `argon2-cffi` (está en requirements.txt); si no está instalado se usa scrypt, que
# viene con Python. PBKDF2 queda al final para leer las contraseñas viejas: se actualizan
# solas al siguiente ingreso.
try:
    import argon2  # noqa: F401

    _PRIMERO = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
except ImportError:
    _PRIMERO = []
PASSWORD_HASHERS = _PRIMERO + [
    "django.contrib.auth.hashers.ScryptPasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

# Solo al correr `manage.py test`: cifrado de contraseñas rápido (las pruebas crean muchos
# usuarios y el cifrado real es lento a propósito). El sitio sigue usando el seguro.
if len(sys.argv) > 1 and sys.argv[1] == "test":
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# --------------------------------------------------------------------------
# Idioma y zona horaria
# --------------------------------------------------------------------------
LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Archivos estáticos y subidos
# --------------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# --------------------------------------------------------------------------
# Correo
# --------------------------------------------------------------------------
if env("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
    EMAIL_USE_TLS = env("EMAIL_USE_TLS", "1") == "1"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "HI-TRAMATIC <hi.tramatic@gmail.com>")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"consola": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["consola"], "level": "INFO"},
}

# --------------------------------------------------------------------------
# Datos del taller (se muestran en el sitio; edítalos aquí)
# --------------------------------------------------------------------------
TALLER = {
    "nombre": "HI-TRAMATIC",
    "razon_social": "HI-TRAMATIC S.A.S.",
    "nit": "(por definir)",  # aparece en el comprobante de venta en PDF. COMPLÉTALO.
    "direccion": "Av. Calle 33 # 78-125, Laureles",
    "ciudad": "Medellín, Antioquia",
    "mapa_consulta": "Av. Calle 33 #78-125, Laureles, Medellín, Colombia",
    "whatsapp": "573124819039",  # con indicativo de país, sin + ni espacios
    "telefono_visible": "312 481 9039",
    "correo": "hi.tramatic@gmail.com",
    "horario": [
        ("Lunes a viernes", "7:00 a. m. – 6:00 p. m."),
        ("Sábados", "7:00 a. m. – 1:00 p. m."),
        ("Domingos", "Cerrado"),
    ],
    # Si "url" está vacío, la red se muestra como texto sin enlace.
    "redes": [
        {"nombre": "Instagram", "usuario": "@hi.tramatic", "url": "https://www.instagram.com/hi.tramatic/"},
        {"nombre": "TikTok", "usuario": "@hitramatic0", "url": "https://www.tiktok.com/@hitramatic0"},
        {"nombre": "Facebook", "usuario": "HI-Tramatic", "url": ""},
    ],
    "anios_experiencia": 30,
    "garantia_meses": 4,
    "resenas": {"puntaje": "5.0", "cantidad": 20},  # Google; actualizar a mano
    "resenas_url": "https://www.google.com/maps/search/?api=1&query=HI-TRAMATIC%20Laureles%20Medell%C3%ADn",
    # Reseñas reales de Google para el inicio: {"texto": "...", "nombre": "..."}. Vacío = no se muestran.
    "testimonios": [],
    "equipos_diagnostico": ["Launch", "Thinkcar", "X100", "iON"],
    "equipos_programacion": ["Godiag", "Flex"],
}

# --------------------------------------------------------------------------
# Reglas de las citas (todo editable aquí)
# --------------------------------------------------------------------------
CITAS = {
    "CAPACIDAD": 1,              # una cita por franja: una hora tomada no la puede tomar nadie más
    "DURACION_MIN": 30,          # duración por defecto de una cita nueva
    "PASO_MIN": 30,              # separación entre horas ofrecidas
    "MIN_DIAS_ANTICIPACION": 1,  # se agenda desde mañana
    "MAX_DIAS_ANTICIPACION": 60,
    "HORAS_LIMITE_CAMBIO": 6,    # el cliente puede cancelar/reprogramar hasta 6 h antes
    # día de la semana (0 = lunes ... 6 = domingo) -> (apertura, cierre)
    "HORARIO": {
        0: (time(7, 0), time(18, 0)),
        1: (time(7, 0), time(18, 0)),
        2: (time(7, 0), time(18, 0)),
        3: (time(7, 0), time(18, 0)),
        4: (time(7, 0), time(18, 0)),
        5: (time(7, 0), time(13, 0)),
    },
}

# --------------------------------------------------------------------------
# Tienda (no hay pago en línea: el cliente paga por transferencia o en el taller)
# --------------------------------------------------------------------------
TIENDA = {
    # Se envían por correo al cliente que elige transferencia. COMPLETA ESTOS DATOS.
    "datos_transferencia": (
        "Banco: (por definir)\n"
        "Cuenta de ahorros: (por definir)\n"
        "Titular: HI-TRAMATIC S.A.S.\n"
        "NIT: (por definir)"
    ),
}

# Plazo para pagar un pedido antes de que se cancele solo y el stock se libere.
PEDIDO_MINUTOS_PAGO = 20    # botón «Pagar»
PEDIDO_HORAS_WHATSAPP = 24  # botón «Comprar por WhatsApp» (el pago se acuerda por el chat)
