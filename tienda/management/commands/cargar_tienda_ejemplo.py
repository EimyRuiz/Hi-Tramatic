"""Carga las categorías de la tienda y productos de EJEMPLO para ver cómo se ve.

    python manage.py cargar_tienda_ejemplo           # crea categorías y productos de ejemplo
    python manage.py cargar_tienda_ejemplo --borrar  # quita los productos de ejemplo

Los precios y referencias son inventados: cámbialos en el admin o bórralos
antes de publicar el sitio. Las categorías sí son las del taller.
"""
from django.core.management.base import BaseCommand

from tienda import inventario
from tienda.models import IVA_GENERAL, Categoria, Producto

CATEGORIAS = [
    ("Kits de reparación", "Juegos completos de empaques, sellos, discos y bandas para reconstruir la caja."),
    ("Filtros", "Filtros de aceite para cajas automáticas y CVT."),
    ("Cuerpos de válvulas", "Cuerpos de válvulas nuevos y reconstruidos, probados en banco."),
    ("Módulos TCM", "Módulos de control de transmisión. Se entregan programados para tu vehículo."),
    ("Solenoides", "Solenoides de cambio, de presión y de convertidor."),
    ("Aceites ATF", "Aceite para cajas automáticas, CVT y doble embrague."),
    ("Convertidores de torque", "Convertidores nuevos y reconstruidos."),
    ("Repuestos varios", "Discos, bandas, bombas, empaques de cárter, sensores y más."),
]

# (categoría, nombre, referencia, marca, compatibilidad, precio CON IVA o None, stock, destacado, descripción)
PRODUCTOS = [
    ("Kits de reparación", "Kit de reparación 6T30 / 6T40", "EJ-KIT-6T40", "Transtec",
     "6T30 / 6T40 · Chevrolet Cruze, Sonic, Tracker", 690000, 4, True,
     "Kit master con empaques, sellos, anillos de teflón, discos de fricción y placas de acero."),
    ("Kits de reparación", "Kit de reparación A4CF1 / A4CF2", "EJ-KIT-A4CF", "Transtec",
     "A4CF1 / A4CF2 · Hyundai i10, Accent, Kia Picanto, Rio", 520000, 6, False,
     "Juego completo de empaques y sellos con discos de fricción."),
    ("Kits de reparación", "Kit de empaques y sellos DPO / AL4", "EJ-KIT-AL4", "Alto",
     "DPO / AL4 · Renault Logan, Sandero, Duster, Peugeot 206, 307", 310000, 8, False,
     "Empaques y sellos para el overhaul de la caja DPO."),
    ("Filtros", "Filtro de aceite caja 6T40", "EJ-FIL-6T40", "ACDelco",
     "6T30 / 6T40 · Chevrolet Cruze, Sonic", 95000, 15, False, ""),
    ("Filtros", "Filtro de aceite caja A6MF / A6LF", "EJ-FIL-A6", "Hyundai Mobis",
     "A6MF1 / A6LF1 · Hyundai Tucson, Santa Fe, Kia Sportage, Sorento", 118000, 10, True, ""),
    ("Filtros", "Filtro CVT Nissan JF011E", "EJ-FIL-JF011", "Nissan",
     "JF011E · Nissan X-Trail, Qashqai, Sentra", 135000, 0, False, "Incluye empaque."),
    ("Cuerpos de válvulas", "Cuerpo de válvulas 6T40 reconstruido", "EJ-CV-6T40", "HI-TRAMATIC",
     "6T40 · Chevrolet Cruze, Sonic, Tracker", 1450000, 2, True,
     "Reconstruido y probado en banco en nuestro taller. Garantía de 4 meses."),
    ("Cuerpos de válvulas", "Cuerpo de válvulas DPO / AL4", "EJ-CV-AL4", "HI-TRAMATIC",
     "DPO / AL4 · Renault, Peugeot, Citroën", 1180000, 1, False,
     "Reconstruido con solenoides probados."),
    ("Módulos TCM", "Módulo TCM 6T40 (programado)", "EJ-TCM-6T40", "GM",
     "6T40 · Chevrolet Cruze, Sonic", None, 0, True,
     "Lo programamos con el VIN de tu vehículo. Escríbenos para cotizarlo."),
    ("Módulos TCM", "Módulo TCM Ford Powershift DPS6", "EJ-TCM-DPS6", "Ford",
     "DPS6 · Ford Fiesta, EcoSport, Focus", None, 0, False,
     "Disponibilidad y precio según el número de parte."),
    ("Solenoides", "Solenoide de presión EPC A4CF", "EJ-SOL-A4CF", "Hyundai Mobis",
     "A4CF1 / A4CF2 · Hyundai, Kia", 210000, 5, False, ""),
    ("Solenoides", "Juego de solenoides 6T40", "EJ-SOL-6T40", "ACDelco",
     "6T30 / 6T40 · Chevrolet", 780000, 2, False, "Bloque de solenoides completo."),
    ("Aceites ATF", "Aceite ATF Dexron VI · 1 cuarto", "EJ-ATF-DVI", "ACDelco",
     "Cajas GM 6T30, 6T40, 6L80 y otras que pidan Dexron VI", 48000, 40, False,
     "Una caja 6T40 necesita en promedio 6 a 8 cuartos en un cambio completo."),
    ("Aceites ATF", "Aceite CVT NS-3 · 4 litros", "EJ-ATF-NS3", "Nissan",
     "CVT Nissan JF011E, JF015E, JF016E", 265000, 12, False, ""),
    ("Convertidores de torque", "Convertidor de torque A4CF reconstruido", "EJ-CON-A4CF", "HI-TRAMATIC",
     "A4CF1 / A4CF2 · Hyundai, Kia", 890000, 1, False, "Reconstruido y balanceado."),
    ("Repuestos varios", "Empaque de cárter 6T40", "EJ-EMP-6T40", "Fel-Pro",
     "6T30 / 6T40 · Chevrolet", 65000, 20, False, ""),

    # Más productos de ejemplo
    ("Kits de reparación", "Kit de reparación U340E / U341E", "EJ-KIT-U340", "Transtec",
     "U340E / U341E · Toyota Corolla, Yaris, Rav4", 560000, 5, True,
     "Empaques, sellos, anillos y discos de fricción para el overhaul completo."),
    ("Kits de reparación", "Kit de reparación 4F27E / FN4A-EL", "EJ-KIT-4F27", "Alto",
     "4F27E / FN4A-EL · Ford Fiesta, Focus, Mazda 3", 480000, 4, False,
     "Juego de empaques y sellos con discos de fricción."),
    ("Kits de reparación", "Kit de reparación 09G / TF-60SN", "EJ-KIT-09G", "Transtec",
     "09G / TF-60SN · Volkswagen Jetta, Golf, Tiguan", 640000, 3, False,
     "Kit master para la caja Aisin de 6 velocidades."),
    ("Kits de reparación", "Kit de embrague Powershift DPS6", "EJ-KIT-DPS6", "LuK",
     "DPS6 · Ford Fiesta, EcoSport, Focus", 1350000, 2, True,
     "Doble embrague con rodamiento. Recomendamos instalarlo en el taller para la calibración."),
    ("Filtros", "Filtro de aceite caja U340E", "EJ-FIL-U340", "Toyota",
     "U340E / U341E · Toyota Corolla, Yaris", 88000, 12, False, "Incluye empaque."),
    ("Filtros", "Filtro de aceite caja 4F27E", "EJ-FIL-4F27", "Motorcraft",
     "4F27E / FN4A-EL · Ford, Mazda", 92000, 9, False, ""),
    ("Filtros", "Filtro CVT Jatco JF015E", "EJ-FIL-JF015", "Nissan",
     "JF015E · Nissan March, Versa, Note", 125000, 7, False, "Filtro interno con empaque de cárter."),
    ("Filtros", "Filtro de aceite DSG DQ250", "EJ-FIL-DQ250", "Mann-Filter",
     "DQ250 (02E) · Volkswagen Golf GTI, Audi A3", 145000, 6, False, "Cartucho del filtro externo con O-ring."),
    ("Cuerpos de válvulas", "Cuerpo de válvulas U340E reconstruido", "EJ-CV-U340", "HI-TRAMATIC",
     "U340E / U341E · Toyota Corolla, Yaris", 1290000, 1, False,
     "Reconstruido y probado en banco en nuestro taller. Garantía de 4 meses."),
    ("Cuerpos de válvulas", "Cuerpo de válvulas A6MF / A6LF", "EJ-CV-A6", "Hyundai Mobis",
     "A6MF1 / A6LF1 · Hyundai Tucson, Kia Sportage", 1690000, 1, False, "Nuevo, con solenoides."),
    ("Módulos TCM", "Módulo mecatrónico DSG DQ200", "EJ-TCM-DQ200", "Volkswagen",
     "DQ200 (0AM) · Volkswagen Polo, Golf, Audi A1", None, 0, False,
     "Se cotiza según el número de parte. Lo instalamos y adaptamos con scanner."),
    ("Módulos TCM", "Módulo TCM A6GF1 (programado)", "EJ-TCM-A6GF", "Hyundai Mobis",
     "A6GF1 · Hyundai Accent, Elantra, Kia Rio", None, 0, False,
     "Lo programamos con el VIN de tu vehículo. Escríbenos para cotizarlo."),
    ("Solenoides", "Solenoide de cambio U340E (SL1 / SL2)", "EJ-SOL-U340", "Aisin",
     "U340E / U341E · Toyota", 185000, 6, False, ""),
    ("Solenoides", "Solenoide de convertidor TCC 4F27E", "EJ-SOL-4F27", "Motorcraft",
     "4F27E / FN4A-EL · Ford, Mazda", 165000, 4, False, ""),
    ("Solenoides", "Juego de solenoides DPO / AL4", "EJ-SOL-AL4", "Valeo",
     "DPO / AL4 · Renault, Peugeot, Citroën", 690000, 3, True,
     "Juego completo de electroválvulas: soluciona la mayoría de fallas de cambio en la DPO."),
    ("Aceites ATF", "Aceite ATF WS Toyota · 1 litro", "EJ-ATF-WS", "Toyota",
     "Cajas Toyota U340E, U660E, Aisin que pidan WS", 62000, 30, False, ""),
    ("Aceites ATF", "Aceite ATF SP-IV · 1 litro", "EJ-ATF-SP4", "Hyundai Mobis",
     "Cajas Hyundai y Kia A4CF, A6MF, A6GF", 55000, 36, False,
     "Una caja A6MF lleva unos 7 litros en un cambio completo."),
    ("Aceites ATF", "Aceite DSG doble embrague · 1 litro", "EJ-ATF-DSG", "Pentosin",
     "Cajas DSG en baño de aceite DQ250, DQ500", 78000, 18, False, ""),
    ("Aceites ATF", "Aceite ATF Mercon LV · 1 cuarto", "EJ-ATF-MLV", "Motorcraft",
     "Cajas Ford 6F35, 6R80 y otras que pidan Mercon LV", 46000, 25, False, ""),
    ("Convertidores de torque", "Convertidor de torque 6T40 reconstruido", "EJ-CON-6T40", "HI-TRAMATIC",
     "6T30 / 6T40 · Chevrolet Cruze, Sonic", 980000, 2, True, "Reconstruido, soldado y balanceado."),
    ("Convertidores de torque", "Convertidor de torque U340E nuevo", "EJ-CON-U340", "Exedy",
     "U340E / U341E · Toyota Corolla, Yaris", 1150000, 1, False, ""),
    ("Repuestos varios", "Bomba de aceite A4CF", "EJ-BOM-A4CF", "Hyundai Mobis",
     "A4CF1 / A4CF2 · Hyundai, Kia", 420000, 2, False, ""),
    ("Repuestos varios", "Sensor de velocidad de entrada 6T40", "EJ-SEN-6T40", "ACDelco",
     "6T30 / 6T40 · Chevrolet", 145000, 5, False, ""),
    ("Repuestos varios", "Banda de freno 2-4 4F27E", "EJ-BAN-4F27", "Alto",
     "4F27E / FN4A-EL · Ford, Mazda", 135000, 3, False, ""),
    ("Repuestos varios", "Soporte de caja Chevrolet Cruze", "EJ-SOP-CRUZE", "Chevrolet",
     "Chevrolet Cruze 1.8 automático", 210000, 4, False, "Soporte trasero de la transmisión."),
]


class Command(BaseCommand):
    help = "Crea las categorías de la tienda y productos de ejemplo (precios inventados)."

    def add_arguments(self, parser):
        parser.add_argument("--borrar", action="store_true", help="Quita los productos de ejemplo.")

    def handle(self, *args, borrar=False, **opciones):
        refs = [p[2] for p in PRODUCTOS]
        if borrar:
            n, _ = Producto.objects.filter(referencia__in=refs).delete()
            self.stdout.write(self.style.SUCCESS(f"Se borraron {n} productos de ejemplo."))
            return

        categorias = {}
        for orden, (nombre, descripcion) in enumerate(CATEGORIAS, start=1):
            categorias[nombre], _ = Categoria.objects.get_or_create(
                nombre=nombre, defaults={"descripcion": descripcion, "orden": orden}
            )

        creados = 0
        for cat, nombre, ref, marca, compat, precio, stock, destacado, desc in PRODUCTOS:
            if Producto.objects.filter(referencia=ref).exists():
                continue
            producto = Producto(
                categoria=categorias[cat], nombre=nombre, referencia=ref, marca=marca, compatibilidad=compat,
                stock=stock, destacado=destacado, descripcion=desc,
            )
            producto.fijar_precio(precio, IVA_GENERAL)
            producto.save()
            inventario.registrar_inicial(producto)
            creados += 1
        self.stdout.write(self.style.SUCCESS(
            f"{len(categorias)} categorías y {creados} productos de ejemplo nuevos."
        ))
        self.stdout.write(self.style.WARNING(
            "Los precios y referencias (EJ-...) son inventados. Cámbialos en el admin o bórralos "
            "con --borrar antes de publicar."
        ))
