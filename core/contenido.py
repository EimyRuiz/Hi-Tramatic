"""Textos del sitio público. Edítalos aquí sin tocar las plantillas."""
from django.conf import settings


def servicios():
    garantia = settings.TALLER["garantia_meses"]
    return [
        {
            "slug": "cajas",
            "icono": "llave",
            "numero": "01",
            "titulo": "Reparación de cajas automáticas",
            "resumen": "Reparación de todo tipo de cajas automáticas, de cualquier marca.",
            "puntos": [
                f"Garantía de {garantia} meses en la reparación",
                "Todas las marcas y todo tipo de caja",
                "El diagnóstico define si el vehículo debe quedarse en el taller",
            ],
        },
        {
            "slug": "mantenimiento",
            "icono": "engranaje",
            "numero": "02",
            "titulo": "Mantenimiento completo",
            "resumen": "Mantenimiento de la caja con repuestos nuevos.",
            "puntos": [
                "Repuestos nuevos",
                "Mantenimiento completo, no parches",
                "Para cualquier marca de vehículo",
            ],
        },
        {
            "slug": "diagnostico",
            "icono": "scanner",
            "numero": "03",
            "titulo": "Diagnóstico con scanner profesional",
            "resumen": "Lectura y análisis de fallas con equipos de diagnóstico profesionales.",
            "puntos": [
                "Equipos: " + ", ".join(settings.TALLER["equipos_diagnostico"]),
                "Cita de 30 minutos a 1 hora, según el caso",
                "Recibimos todas las marcas",
            ],
        },
        {
            "slug": "modulos",
            "icono": "chip",
            "numero": "04",
            "titulo": "Programación de módulos",
            "resumen": "Programación de módulos de primera, segunda y tercera generación.",
            "puntos": [
                "Módulos de 1.ª, 2.ª y 3.ª generación",
                "Programación con " + " y ".join(settings.TALLER["equipos_programacion"]),
                "Para cualquier marca de vehículo",
            ],
        },
    ]


PROCESO = [
    {
        "numero": "1",
        "titulo": "Agenda tu cita",
        "icono": "calendario",
        "texto": "Elige el día y la hora en la web. Se confirma al instante.",
    },
    {
        "numero": "2",
        "titulo": "Diagnóstico con scanner",
        "icono": "scanner",
        "texto": "Revisamos tu vehículo con equipos profesionales y definimos si debe quedarse en el taller.",
    },
    {
        "numero": "3",
        "titulo": "Cotización",
        "icono": "recibo",
        "texto": "Cada caso se cotiza después del diagnóstico, con el valor claro antes de empezar.",
    },
    {
        "numero": "4",
        "titulo": "Reparación y entrega",
        "icono": "escudo",
        "texto": "Reparamos tu caja o módulo y te entregamos el vehículo con garantía.",
    },
]
