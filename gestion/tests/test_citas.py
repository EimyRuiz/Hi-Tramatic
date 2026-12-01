"""Citas en el panel de gestión: python manage.py test gestion"""
from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from citas.models import Cita, DiaNoLaborable
from citas.services import franjas_para_personal
from gestion.roles import asignar_rol

Usuario = get_user_model()


def proximo(dia_semana, minimo=3):
    fecha = timezone.localdate() + timedelta(days=minimo)
    while fecha.weekday() != dia_semana:
        fecha += timedelta(days=1)
    return fecha


class Base(TestCase):
    def setUp(self):
        self.cliente = Usuario.objects.create_user(
            email="cliente@example.com", password="x", first_name="Ana", last_name="Pérez", telefono="3001234567"
        )
        self.vehiculo = self.cliente.vehiculos.create(marca="Chevrolet", modelo="Cruze", anio=2016, placa="ABC123")
        self.martes = proximo(1)
        self.cita = self.crear(self.martes, 9)
        self.admin = self.personal("hermana@example.com", "administradora")
        self.supervisor = self.personal("papa@example.com", "supervisor")
        mail.outbox.clear()

    def crear(self, fecha, hora, estado=Cita.Estado.CONFIRMADA, cliente=None):
        cliente = cliente or self.cliente
        vehiculo = self.vehiculo if cliente == self.cliente else cliente.vehiculos.get_or_create(marca="Kia", modelo="Rio", anio=2018)[0]
        return Cita.objects.create(
            cliente=cliente, vehiculo=vehiculo, fecha=fecha, hora=time(hora),
            falla="Golpe fuerte al pasar de 2 a 3", estado=estado,
        )

    def personal(self, email, rol):
        u = Usuario.objects.create_user(email=email, password="x", first_name="X")
        asignar_rol(u, rol)
        return u

    def url(self, nombre):
        return reverse(f"gestion:{nombre}", args=[self.cita.pk])

    def recargar(self):
        self.cita.refresh_from_db()
        return self.cita


class DetalleTests(Base):
    def test_muestra_vehiculo_falla_y_cliente(self):
        self.client.force_login(self.admin)
        r = self.client.get(self.url("cita"))
        for texto in ("Chevrolet", "Cruze", "2016", "ABC123", "Golpe fuerte al pasar de 2 a 3",
                      "Ana Pérez", "3001234567", "wa.me/573001234567", "Posponer"):
            self.assertContains(r, texto)

    def test_supervisor_ve_el_detalle_sin_acciones(self):
        self.client.force_login(self.supervisor)
        r = self.client.get(self.url("cita"))
        self.assertContains(r, "Golpe fuerte")
        self.assertNotContains(r, "Posponer")
        self.assertNotContains(r, "Marcar como completada")

    def test_cliente_recibe_403(self):
        self.client.force_login(self.cliente)
        for nombre in ("cita", "cita_posponer", "cita_franjas"):
            self.assertEqual(self.client.get(self.url(nombre)).status_code, 403, nombre)

    def test_calendario_enlaza_al_detalle(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("gestion:citas"), {"anio": self.martes.year, "mes": self.martes.month, "dia": self.martes.isoformat()})
        self.assertContains(r, self.url("cita"))
        self.assertContains(r, "Chevrolet Cruze 2016")

    def test_la_direccion_vieja_del_calendario_redirige(self):
        r = self.client.get(reverse("citas:calendario") + "?dia=2026-12-01")
        self.assertRedirects(r, reverse("gestion:citas") + "?dia=2026-12-01", fetch_redirect_response=False)


class PosponerTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.nueva = proximo(3)  # jueves

    def posponer(self, fecha, hora, nota=""):
        return self.client.post(self.url("cita_posponer"), {"fecha": fecha.isoformat(), "hora": hora, "nota": nota})

    def test_posponer_cambia_estado_y_avisa_al_cliente(self):
        r = self.posponer(self.nueva, "11:00", "No llegó el repuesto")
        self.assertRedirects(r, self.url("cita"))
        c = self.recargar()
        self.assertEqual((c.fecha, c.hora, c.estado), (self.nueva, time(11), Cita.Estado.POSPUESTA))
        self.assertEqual(c.nota_taller, "No llegó el repuesto")
        self.assertFalse(c.recordatorio_enviado)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("pospuesta", mail.outbox[0].subject)
        self.assertIn("No llegó el repuesto", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["cliente@example.com"])

    def test_no_pospone_a_una_hora_sin_cupo(self):
        otro = Usuario.objects.create_user(email="otro@example.com", password="x")
        self.crear(self.nueva, 10, cliente=otro)  # 10:00 ya es de otro cliente
        r = self.posponer(self.nueva, "10:00")
        self.assertContains(r, "no está disponible")
        self.assertEqual(self.recargar().fecha, self.martes)
        self.assertEqual(len(mail.outbox), 0)

    def test_no_pospone_a_un_dia_donde_el_vehiculo_ya_tiene_cita(self):
        self.crear(self.nueva, 15)  # mismo carro, otra cita ese día
        r = self.posponer(self.nueva, "11:00")
        self.assertContains(r, "Este vehículo ya tiene otra cita ese día")
        self.assertEqual(self.recargar().fecha, self.martes)
        self.assertEqual(len(mail.outbox), 0)

    def test_no_pospone_a_un_dia_cerrado_ni_pasado(self):
        DiaNoLaborable.objects.create(fecha=self.nueva, motivo="Festivo")
        self.assertContains(self.posponer(self.nueva, "10:00"), "cerrado")
        ayer = timezone.localdate() - timedelta(days=1)
        self.assertContains(self.posponer(ayer, "10:00"), "fecha futura")
        self.assertEqual(self.recargar().estado, Cita.Estado.CONFIRMADA)

    def test_la_propia_cita_no_ocupa_su_cupo(self):
        # 9:00 es de esta misma cita: al moverla puede quedarse ahí, pero nadie más puede tomarla.
        self.assertIn(time(9, 30), franjas_para_personal(self.martes, 30, self.cita.pk))
        self.assertIn(time(9), franjas_para_personal(self.martes, 30, self.cita.pk))
        self.assertNotIn(time(9), franjas_para_personal(self.martes, 30))

    def test_el_personal_puede_usar_hoy_pero_no_horas_pasadas(self):
        hoy = timezone.localdate()
        horas = franjas_para_personal(hoy, 30)
        ahora = timezone.localtime().time()
        self.assertTrue(all(h > ahora for h in horas))

    def test_endpoint_de_horas(self):
        r = self.client.get(self.url("cita_franjas"), {"fecha": self.nueva.isoformat()})
        valores = [f["valor"] for f in r.json()["franjas"]]
        self.assertIn("07:00", valores)
        self.assertIn("17:30", valores)

    def test_no_pospone_una_cita_cancelada(self):
        Cita.objects.filter(pk=self.cita.pk).update(estado=Cita.Estado.CANCELADA)
        r = self.client.get(self.url("cita_posponer"))
        self.assertRedirects(r, self.url("cita"))


class AccionesTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_confirmar_una_pospuesta(self):
        Cita.objects.filter(pk=self.cita.pk).update(estado=Cita.Estado.POSPUESTA)
        self.client.post(self.url("cita_confirmar"))
        self.assertEqual(self.recargar().estado, Cita.Estado.CONFIRMADA)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("confirmada", mail.outbox[0].subject)

    def test_no_confirma_una_que_no_esta_pospuesta(self):
        r = self.client.post(self.url("cita_confirmar"), follow=True)
        self.assertContains(r, "Solo se confirma una cita pospuesta")
        self.assertEqual(len(mail.outbox), 0)

    def test_completar(self):
        self.client.post(self.url("cita_completar"))
        self.assertEqual(self.recargar().estado, Cita.Estado.COMPLETADA)
        self.assertEqual(len(mail.outbox), 0)

    def test_cancelar_con_motivo_avisa_al_cliente(self):
        self.client.post(self.url("cita_cancelar"), {"motivo": "El técnico está incapacitado"})
        c = self.recargar()
        self.assertEqual(c.estado, Cita.Estado.CANCELADA)
        self.assertEqual(c.nota_taller, "El técnico está incapacitado")
        self.assertIn("cancelada", mail.outbox[0].subject)
        self.assertIn("incapacitado", mail.outbox[0].body)
        # una cita cancelada ya no se completa
        r = self.client.post(self.url("cita_completar"), follow=True)
        self.assertContains(r, "ya no se puede cambiar")

    def test_las_acciones_solo_aceptan_post(self):
        for nombre in ("cita_confirmar", "cita_completar", "cita_cancelar"):
            self.assertEqual(self.client.get(self.url(nombre)).status_code, 405, nombre)


class SupervisorNoCambiaCitasTests(Base):
    def test_todas_las_acciones_dan_403_y_no_cambian_nada(self):
        Cita.objects.filter(pk=self.cita.pk).update(estado=Cita.Estado.POSPUESTA)
        self.client.force_login(self.supervisor)
        fecha = proximo(3)
        respuestas = [
            self.client.get(self.url("cita_posponer")),
            self.client.post(self.url("cita_posponer"), {"fecha": fecha.isoformat(), "hora": "11:00"}),
            self.client.get(self.url("cita_franjas"), {"fecha": fecha.isoformat()}),
            self.client.post(self.url("cita_confirmar")),
            self.client.post(self.url("cita_completar")),
            self.client.post(self.url("cita_cancelar")),
        ]
        self.assertEqual([r.status_code for r in respuestas], [403] * 6)
        c = self.recargar()
        self.assertEqual((c.fecha, c.estado), (self.martes, Cita.Estado.POSPUESTA))
        self.assertEqual(len(mail.outbox), 0)
