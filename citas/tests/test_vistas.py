"""Pruebas con Django: python manage.py test"""
from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from citas.models import Cita, DiaNoLaborable
from citas.services import HoraOcupada, VehiculoYaAgendado, crear_cita, franjas_disponibles

Usuario = get_user_model()

DATOS_CITA = dict(
    tipo="diagnostico", marca="Renault", modelo="Duster", anio=2018, falla="Golpe al cambiar de marcha"
)


def proximo(dia_semana, minimo=3):
    """Primera fecha con ese día de la semana (0 = lunes) a `minimo` días o más desde hoy."""
    fecha = timezone.localdate() + timedelta(days=minimo)
    while fecha.weekday() != dia_semana:
        fecha += timedelta(days=1)
    return fecha


def nuevo_usuario(email="ana@example.com", **extra):
    return Usuario.objects.create_user(
        email=email, password="Clave-Segura-2026", first_name="Ana", last_name="Pérez", **extra
    )


class DisponibilidadTests(TestCase):
    def test_no_se_agenda_el_mismo_dia(self):
        self.assertEqual(franjas_disponibles(timezone.localdate()), [])

    def test_domingo_cerrado(self):
        self.assertEqual(franjas_disponibles(proximo(6)), [])

    def test_dia_no_laborable(self):
        fecha = proximo(2)
        DiaNoLaborable.objects.create(fecha=fecha, motivo="Festivo")
        self.assertEqual(franjas_disponibles(fecha), [])

    def test_una_hora_tomada_deja_de_ofrecerse(self):
        fecha, hora = proximo(2), time(9, 0)
        self.assertIn(hora, franjas_disponibles(fecha))
        crear_cita(nuevo_usuario("a@example.com"), fecha=fecha, hora=hora, **DATOS_CITA)
        self.assertNotIn(hora, franjas_disponibles(fecha))
        self.assertIn(time(9, 30), franjas_disponibles(fecha))

    def test_otro_cliente_no_puede_tomar_la_misma_hora(self):
        fecha, hora = proximo(2), time(9, 0)
        crear_cita(nuevo_usuario("a@example.com"), fecha=fecha, hora=hora, **DATOS_CITA)
        with self.assertRaises(HoraOcupada):
            crear_cita(nuevo_usuario("b@example.com"), fecha=fecha, hora=hora, **DATOS_CITA)
        self.assertEqual(Cita.objects.count(), 1)

    def test_el_mismo_cliente_no_puede_tomar_su_hora_dos_veces(self):
        usuario = nuevo_usuario()
        fecha, hora = proximo(2), time(9, 0)
        crear_cita(usuario, fecha=fecha, hora=hora, **DATOS_CITA)
        with self.assertRaises(HoraOcupada):  # aunque sea con otro carro
            crear_cita(usuario, fecha=fecha, hora=hora, **{**DATOS_CITA, "marca": "Mazda", "modelo": "3"})
        self.assertEqual(Cita.objects.count(), 1)

    def test_un_vehiculo_no_tiene_dos_citas_el_mismo_dia(self):
        usuario = nuevo_usuario()
        fecha = proximo(2)
        crear_cita(usuario, fecha=fecha, hora=time(9, 0), **DATOS_CITA)
        # Mismo carro (sin importar mayúsculas), otra hora del mismo día: no se permite.
        with self.assertRaises(VehiculoYaAgendado):
            crear_cita(usuario, fecha=fecha, hora=time(15, 0), **{**DATOS_CITA, "marca": "renault"})
        self.assertEqual(Cita.objects.count(), 1)

    def test_la_base_de_datos_rechaza_dos_citas_del_mismo_carro_el_mismo_dia(self):
        fecha = proximo(2)
        primera = crear_cita(nuevo_usuario(), fecha=fecha, hora=time(9, 0), **DATOS_CITA)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Cita.objects.create(
                cliente=primera.cliente, vehiculo=primera.vehiculo, fecha=fecha, hora=time(15, 0), falla="x"
            )

    def test_el_vehiculo_si_puede_agendar_otro_dia_u_otro_carro_el_mismo_dia(self):
        usuario = nuevo_usuario()
        fecha = proximo(2)
        crear_cita(usuario, fecha=fecha, hora=time(9, 0), **DATOS_CITA)
        crear_cita(usuario, fecha=proximo(3), hora=time(9, 0), **DATOS_CITA)
        crear_cita(usuario, fecha=fecha, hora=time(10, 0), **{**DATOS_CITA, "marca": "Mazda", "modelo": "3"})
        self.assertEqual(Cita.objects.count(), 3)

    def test_cita_cancelada_libera_el_dia_del_vehiculo(self):
        usuario = nuevo_usuario()
        fecha = proximo(2)
        cita = crear_cita(usuario, fecha=fecha, hora=time(9, 0), **DATOS_CITA)
        cita.estado = Cita.Estado.CANCELADA
        cita.save()
        crear_cita(usuario, fecha=fecha, hora=time(15, 0), **DATOS_CITA)
        self.assertEqual(Cita.objects.filter(estado=Cita.Estado.CONFIRMADA).count(), 1)

    def test_la_base_de_datos_rechaza_dos_citas_activas_en_la_misma_franja(self):
        # Simula dos envíos simultáneos que pasaron la validación a la vez.
        fecha, hora = proximo(2), time(9, 0)
        primera = crear_cita(nuevo_usuario("a@example.com"), fecha=fecha, hora=hora, **DATOS_CITA)
        otro = nuevo_usuario("b@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Cita.objects.create(cliente=otro, vehiculo=primera.vehiculo, fecha=fecha, hora=hora, falla="x")

    def test_cita_cancelada_libera_el_cupo(self):
        fecha, hora = proximo(2), time(9, 0)
        cita = crear_cita(nuevo_usuario("u@example.com"), fecha=fecha, hora=hora, **DATOS_CITA)
        self.assertNotIn(hora, franjas_disponibles(fecha))
        cita.estado = Cita.Estado.CANCELADA
        cita.save()
        self.assertIn(hora, franjas_disponibles(fecha))


class PaginasPublicasTests(TestCase):
    def test_paginas_publicas_cargan(self):
        for nombre in ("inicio", "servicios", "nosotros", "contacto", "privacidad"):
            with self.subTest(pagina=nombre):
                self.assertEqual(self.client.get(reverse(f"core:{nombre}")).status_code, 200)


class RegistroTests(TestCase):
    def test_registro_crea_cuenta_e_inicia_sesion(self):
        respuesta = self.client.post(
            reverse("cuentas:registro"),
            {
                "first_name": "Eimy",
                "last_name": "Ruiz",
                "email": "Eimy@Example.com",
                "telefono": "312 481 9039",
                "password1": "Clave-Segura-2026",
                "password2": "Clave-Segura-2026",
                "acepta_datos": "on",
            },
        )
        self.assertRedirects(respuesta, reverse("cuentas:panel"))
        usuario = Usuario.objects.get(email="eimy@example.com")
        self.assertEqual(usuario.telefono, "3124819039")
        self.assertEqual(int(self.client.session["_auth_user_id"]), usuario.pk)

    def test_registro_exige_aceptar_datos(self):
        respuesta = self.client.post(
            reverse("cuentas:registro"),
            {
                "first_name": "Eimy",
                "last_name": "Ruiz",
                "email": "eimy@example.com",
                "telefono": "3124819039",
                "password1": "Clave-Segura-2026",
                "password2": "Clave-Segura-2026",
            },
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.exists())


class CitasTests(TestCase):
    def test_agendar_requiere_ingresar(self):
        respuesta = self.client.get(reverse("citas:agendar"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse("cuentas:login"), respuesta["Location"])

    def test_agendar_crea_cita_confirmada_y_envia_correo(self):
        self.client.force_login(nuevo_usuario())
        fecha = proximo(2)
        respuesta = self.client.post(
            reverse("citas:agendar"), {**DATOS_CITA, "fecha": fecha.isoformat(), "hora": "09:30"}
        )
        self.assertRedirects(respuesta, reverse("cuentas:panel"))
        cita = Cita.objects.get()
        self.assertEqual(cita.estado, Cita.Estado.CONFIRMADA)
        self.assertEqual(cita.duracion_min, 30)
        self.assertEqual(cita.vehiculo.marca, "Renault")
        self.assertEqual(len(mail.outbox), 1)

    def test_hora_sin_cupo_se_rechaza(self):
        fecha = proximo(2)
        crear_cita(nuevo_usuario("u@example.com"), fecha=fecha, hora=time(9, 0), **DATOS_CITA)
        self.client.force_login(nuevo_usuario("c@example.com"))
        respuesta = self.client.post(
            reverse("citas:agendar"), {**DATOS_CITA, "fecha": fecha.isoformat(), "hora": "09:00"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Cita.objects.count(), 1)
        self.assertContains(respuesta, "ya no está disponible")

    def test_agendar_el_mismo_carro_dos_veces_el_mismo_dia_muestra_error(self):
        usuario = nuevo_usuario()
        fecha = proximo(2)
        crear_cita(usuario, fecha=fecha, hora=time(9, 0), **DATOS_CITA)
        self.client.force_login(usuario)
        respuesta = self.client.post(
            reverse("citas:agendar"), {**DATOS_CITA, "fecha": fecha.isoformat(), "hora": "14:00"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Ya tienes una cita para tu Renault Duster 2018 ese día")
        self.assertEqual(Cita.objects.count(), 1)

    def test_no_se_reprograma_a_un_dia_donde_el_carro_ya_tiene_cita(self):
        usuario = nuevo_usuario()
        self.client.force_login(usuario)
        crear_cita(usuario, fecha=proximo(2), hora=time(9, 0), **DATOS_CITA)
        otra = crear_cita(usuario, fecha=proximo(3), hora=time(9, 0), **DATOS_CITA)
        respuesta = self.client.post(
            reverse("citas:reprogramar", args=[otra.pk]), {"fecha": proximo(2).isoformat(), "hora": "15:00"}
        )
        self.assertEqual(respuesta.status_code, 200)
        otra.refresh_from_db()
        self.assertEqual(otra.fecha, proximo(3))

    def test_reprogramar_a_otra_hora_del_mismo_dia_si_se_permite(self):
        usuario = nuevo_usuario()
        self.client.force_login(usuario)
        cita = crear_cita(usuario, fecha=proximo(2), hora=time(9, 0), **DATOS_CITA)
        respuesta = self.client.post(
            reverse("citas:reprogramar", args=[cita.pk]), {"fecha": proximo(2).isoformat(), "hora": "15:00"}
        )
        self.assertRedirects(respuesta, reverse("cuentas:panel"))

    def test_no_se_reprograma_a_una_hora_de_otro_cliente(self):
        fecha = proximo(2)
        crear_cita(nuevo_usuario("otro@example.com"), fecha=fecha, hora=time(11, 0), **DATOS_CITA)
        usuario = nuevo_usuario()
        self.client.force_login(usuario)
        cita = crear_cita(usuario, fecha=fecha, hora=time(10, 0), **DATOS_CITA)
        respuesta = self.client.post(
            reverse("citas:reprogramar", args=[cita.pk]), {"fecha": fecha.isoformat(), "hora": "11:00"}
        )
        self.assertEqual(respuesta.status_code, 200)
        cita.refresh_from_db()
        self.assertEqual(cita.hora, time(10, 0))

    def test_endpoint_de_franjas_del_sabado(self):
        self.client.force_login(nuevo_usuario())
        respuesta = self.client.get(reverse("citas:franjas"), {"fecha": proximo(5).isoformat()})
        franjas = respuesta.json()["franjas"]
        self.assertEqual(franjas[0], {"valor": "07:00", "texto": "7:00 a. m."})
        self.assertEqual(franjas[-1]["valor"], "12:30")

    def test_cancelar_cita_futura(self):
        usuario = nuevo_usuario()
        self.client.force_login(usuario)
        cita = crear_cita(usuario, fecha=proximo(2), hora=time(10, 0), **DATOS_CITA)
        self.client.post(reverse("citas:cancelar", args=[cita.pk]))
        cita.refresh_from_db()
        self.assertEqual(cita.estado, Cita.Estado.CANCELADA)

    def test_no_se_cancela_una_cita_que_ya_paso_o_esta_muy_cerca(self):
        usuario = nuevo_usuario()
        self.client.force_login(usuario)
        cita = crear_cita(usuario, fecha=proximo(2), hora=time(10, 0), **DATOS_CITA)
        Cita.objects.filter(pk=cita.pk).update(fecha=timezone.localdate() - timedelta(days=1))
        self.client.post(reverse("citas:cancelar", args=[cita.pk]))
        cita.refresh_from_db()
        self.assertEqual(cita.estado, Cita.Estado.CONFIRMADA)

    def test_un_cliente_no_puede_cancelar_la_cita_de_otro(self):
        dueno = nuevo_usuario("dueno@example.com")
        cita = crear_cita(dueno, fecha=proximo(2), hora=time(10, 0), **DATOS_CITA)
        self.client.force_login(nuevo_usuario("otro@example.com"))
        respuesta = self.client.post(reverse("citas:cancelar", args=[cita.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_reprogramar_cambia_fecha_y_hora(self):
        usuario = nuevo_usuario()
        self.client.force_login(usuario)
        cita = crear_cita(usuario, fecha=proximo(2), hora=time(10, 0), **DATOS_CITA)
        nueva = proximo(3)
        respuesta = self.client.post(
            reverse("citas:reprogramar", args=[cita.pk]), {"fecha": nueva.isoformat(), "hora": "11:00"}
        )
        self.assertRedirects(respuesta, reverse("cuentas:panel"))
        cita.refresh_from_db()
        self.assertEqual((cita.fecha, cita.hora), (nueva, time(11, 0)))

    def test_calendario_solo_para_el_personal(self):
        url = reverse("gestion:citas")
        self.assertEqual(self.client.get(url).status_code, 302)  # sin sesión: a ingresar
        self.client.force_login(nuevo_usuario())
        self.assertEqual(self.client.get(url).status_code, 403)  # cliente: sin permiso
        personal = nuevo_usuario("personal@example.com", is_staff=True)
        self.client.force_login(personal)
        self.assertEqual(self.client.get(url).status_code, 403)  # personal sin rol: sin permiso
        from gestion.roles import asignar_rol

        asignar_rol(personal, "supervisor")
        self.assertEqual(self.client.get(url).status_code, 200)
