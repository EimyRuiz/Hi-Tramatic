"""Pruebas de las reglas de citas. No necesitan Django ni base de datos:

    python -m pytest citas/tests/test_disponibilidad.py
"""
import unittest
from datetime import date, datetime, time, timedelta, timezone

from citas import disponibilidad as d

HORARIO = {dia: (time(7, 0), time(18, 0)) for dia in range(5)}
HORARIO[5] = (time(7, 0), time(13, 0))

LUNES = date(2026, 11, 23)
SABADO = date(2026, 11, 28)
DOMINGO = date(2026, 11, 29)


class FranjasTests(unittest.TestCase):
    def test_dia_entre_semana_va_de_7_a_17_30(self):
        franjas = d.franjas_del_dia(LUNES, HORARIO, 30)
        self.assertEqual(franjas[0], time(7, 0))
        self.assertEqual(franjas[-1], time(17, 30))
        self.assertEqual(len(franjas), 22)

    def test_sabado_va_de_7_a_12_30(self):
        franjas = d.franjas_del_dia(SABADO, HORARIO, 30)
        self.assertEqual(franjas[-1], time(12, 30))
        self.assertEqual(len(franjas), 12)

    def test_domingo_cerrado(self):
        self.assertEqual(d.franjas_del_dia(DOMINGO, HORARIO, 30), [])
        self.assertFalse(d.cabe_en_horario(DOMINGO, time(9, 0), 30, HORARIO))

    def test_cita_de_una_hora_no_puede_empezar_a_las_17_30(self):
        self.assertTrue(d.cabe_en_horario(LUNES, time(17, 0), 60, HORARIO))
        self.assertFalse(d.cabe_en_horario(LUNES, time(17, 30), 60, HORARIO))
        self.assertTrue(d.cabe_en_horario(LUNES, time(17, 30), 30, HORARIO))

    def test_no_empieza_antes_de_abrir(self):
        self.assertFalse(d.cabe_en_horario(LUNES, time(6, 30), 30, HORARIO))


class CupoTests(unittest.TestCase):
    def test_con_cupo_de_dos_la_tercera_cita_no_entra(self):
        ocupadas = [(time(9, 0), 30), (time(9, 0), 30)]
        self.assertFalse(d.hay_cupo(time(9, 0), 30, ocupadas, 2))
        self.assertTrue(d.hay_cupo(time(9, 30), 30, ocupadas, 2))
        self.assertTrue(d.hay_cupo(time(8, 30), 30, ocupadas, 2))

    def test_con_una_cita_todavia_hay_cupo(self):
        self.assertTrue(d.hay_cupo(time(9, 0), 30, [(time(9, 0), 30)], 2))

    def test_cita_de_una_hora_ocupa_dos_franjas(self):
        ocupadas = [(time(9, 0), 60), (time(9, 0), 30)]
        self.assertFalse(d.hay_cupo(time(9, 0), 30, ocupadas, 2))
        self.assertTrue(d.hay_cupo(time(9, 30), 30, ocupadas, 2))

    def test_no_rechaza_citas_que_si_caben(self):
        # Una cita de 1 h entre dos de 30 min: nunca hay más de 2 a la vez.
        ocupadas = [(time(9, 0), 30), (time(9, 30), 30)]
        self.assertTrue(d.hay_cupo(time(9, 0), 60, ocupadas, 2))

    def test_capacidad_tres(self):
        ocupadas = [(time(9, 0), 30), (time(9, 0), 30)]
        self.assertTrue(d.hay_cupo(time(9, 0), 30, ocupadas, 3))


class FechasTests(unittest.TestCase):
    HOY = date(2026, 11, 17)

    def test_no_se_agenda_el_mismo_dia_pero_si_manana(self):
        self.assertFalse(d.fecha_reservable(self.HOY, self.HOY, 1, 60))
        self.assertTrue(d.fecha_reservable(self.HOY + timedelta(days=1), self.HOY, 1, 60))

    def test_limite_maximo(self):
        self.assertTrue(d.fecha_reservable(self.HOY + timedelta(days=60), self.HOY, 1, 60))
        self.assertFalse(d.fecha_reservable(self.HOY + timedelta(days=61), self.HOY, 1, 60))

    def test_no_se_agenda_en_el_pasado(self):
        self.assertFalse(d.fecha_reservable(self.HOY - timedelta(days=1), self.HOY, 1, 60))


class ModificarTests(unittest.TestCase):
    CITA = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)

    def test_hasta_seis_horas_antes(self):
        self.assertTrue(d.puede_modificar(self.CITA, self.CITA - timedelta(hours=6), 6))
        self.assertTrue(d.puede_modificar(self.CITA, self.CITA - timedelta(hours=30), 6))

    def test_menos_de_seis_horas_ya_no(self):
        self.assertFalse(d.puede_modificar(self.CITA, self.CITA - timedelta(hours=5, minutes=59), 6))
        self.assertFalse(d.puede_modificar(self.CITA, self.CITA + timedelta(minutes=1), 6))


class FormatoTests(unittest.TestCase):
    def test_formato_hora(self):
        self.assertEqual(d.formato_hora(time(7, 0)), "7:00 a. m.")
        self.assertEqual(d.formato_hora(time(12, 30)), "12:30 p. m.")
        self.assertEqual(d.formato_hora(time(13, 0)), "1:00 p. m.")
        self.assertEqual(d.formato_hora(time(17, 30)), "5:30 p. m.")


if __name__ == "__main__":
    unittest.main()
