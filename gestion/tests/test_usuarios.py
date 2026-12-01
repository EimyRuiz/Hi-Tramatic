"""Usuarios en el panel (solo Superadmin): python manage.py test gestion.tests.test_usuarios"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from gestion.roles import ADMINISTRADORA, SUPERVISOR, rol_de
from tienda.models import Pedido

Usuario = get_user_model()
CLAVE = "Clave-Segura-2026"


def crear(email, rol=None, **extra):
    from gestion.roles import asignar_rol

    u = Usuario.objects.create_user(email=email, password=CLAVE, first_name=email.split("@")[0], **extra)
    if rol:
        asignar_rol(u, rol)
    return u


class AccesoUsuariosTests(TestCase):
    def setUp(self):
        self.cliente = crear("cliente@example.com")
        self.admin = crear("hermana@example.com", "administradora")
        self.supervisor = crear("papa@example.com", "supervisor")

    def test_solo_el_superadmin_entra(self):
        urls_get = [reverse("gestion:usuarios"), reverse("gestion:usuario", args=[self.cliente.pk])]
        urls_post = [reverse("gestion:usuario_rol", args=[self.cliente.pk]),
                     reverse("gestion:usuario_activo", args=[self.cliente.pk])]
        for quien in (self.cliente, self.admin, self.supervisor):
            self.client.force_login(quien)
            for url in urls_get:
                self.assertEqual(self.client.get(url).status_code, 403, f"{quien.email} GET {url}")
            for url in urls_post:
                self.assertEqual(self.client.post(url, {"rol": "administradora"}).status_code, 403)
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.is_staff)
        self.assertTrue(self.cliente.is_active)

    def test_sin_sesion_va_a_ingresar(self):
        r = self.client.get(reverse("gestion:usuarios"))
        self.assertEqual(r.status_code, 302)

    def test_las_acciones_solo_aceptan_post(self):
        jefa = Usuario.objects.create_superuser(email="eimy@example.com", password=CLAVE, first_name="Eimy")
        self.client.force_login(jefa)
        self.assertEqual(self.client.get(reverse("gestion:usuario_rol", args=[self.cliente.pk])).status_code, 405)


class GestionUsuariosTests(TestCase):
    def setUp(self):
        self.jefa = Usuario.objects.create_superuser(email="eimy@example.com", password=CLAVE, first_name="Eimy")
        self.cliente = crear("cliente@example.com", telefono="3001234567")
        self.admin = crear("hermana@example.com", "administradora")
        self.client.force_login(self.jefa)

    def rol(self, usuario, rol):
        return self.client.post(reverse("gestion:usuario_rol", args=[usuario.pk]), {"rol": rol}, follow=True)

    def test_lista_filtra_y_busca(self):
        r = self.client.get(reverse("gestion:usuarios"))
        self.assertContains(r, "cliente@example.com")
        self.assertContains(r, "hermana@example.com")
        r = self.client.get(reverse("gestion:usuarios"), {"tipo": "personal"})
        self.assertNotContains(r, "cliente@example.com")
        self.assertContains(r, "hermana@example.com")
        self.assertContains(r, "Superadmin")
        r = self.client.get(reverse("gestion:usuarios"), {"tipo": "clientes"})
        self.assertContains(r, "cliente@example.com")
        self.assertNotContains(r, "hermana@example.com")
        r = self.client.get(reverse("gestion:usuarios"), {"q": "300123"})
        self.assertContains(r, "cliente@example.com")
        self.assertNotContains(r, "hermana@example.com")

    def test_ficha_muestra_pedidos_y_total_pagado(self):
        Pedido.objects.create(cliente=self.cliente, total=50000, estado=Pedido.Estado.PAGADO)
        Pedido.objects.create(cliente=self.cliente, total=20000, estado=Pedido.Estado.CANCELADO)
        r = self.client.get(reverse("gestion:usuario", args=[self.cliente.pk]))
        self.assertEqual(r.context["num_pedidos"], 2)
        self.assertEqual(r.context["comprado"], 50000)
        self.assertContains(r, "Guardar rol")

    def test_dar_rol_de_administradora_abre_el_panel(self):
        self.rol(self.cliente, "administradora")
        self.cliente.refresh_from_db()
        self.assertTrue(self.cliente.is_staff)
        self.assertEqual(rol_de(self.cliente), ADMINISTRADORA)
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("gestion:pedidos")).status_code, 200)
        self.assertEqual(self.client.get(reverse("gestion:usuarios")).status_code, 403)

    def test_cambiar_a_supervisor_y_luego_a_cliente(self):
        self.rol(self.admin, "supervisor")
        self.admin.refresh_from_db()
        self.assertEqual(rol_de(self.admin), SUPERVISOR)
        self.assertFalse(self.admin.groups.filter(name=ADMINISTRADORA).exists())

        r = self.rol(self.admin, "ninguno")
        self.assertContains(r, "sin acceso al panel")
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_staff)
        self.assertFalse(self.admin.groups.exists())
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("gestion:inicio")).status_code, 403)

    def test_personal_sin_rol_puede_quedar_como_cliente(self):
        raro = crear("raro@example.com", is_staff=True)
        r = self.client.get(reverse("gestion:usuarios"), {"tipo": "personal"})
        self.assertContains(r, "Personal sin rol")
        self.rol(raro, "ninguno")
        raro.refresh_from_db()
        self.assertFalse(raro.is_staff)

    def test_rol_invalido_no_cambia_nada(self):
        r = self.rol(self.cliente, "superadmin")
        self.assertContains(r, "Elige un rol válido")
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.is_staff)
        self.assertFalse(self.cliente.is_superuser)

    def test_no_se_cambia_el_rol_a_si_misma_ni_a_otro_superadmin(self):
        r = self.rol(self.jefa, "ninguno")
        self.assertContains(r, "Es tu propia cuenta")
        self.jefa.refresh_from_db()
        self.assertTrue(self.jefa.is_staff and self.jefa.is_superuser)

        otro = Usuario.objects.create_superuser(email="otro@example.com", password=CLAVE, first_name="Otro")
        r = self.rol(otro, "supervisor")
        self.assertContains(r, "Superadmin")
        self.assertFalse(otro.groups.exists())
        r = self.client.post(reverse("gestion:usuario_activo", args=[otro.pk]), follow=True)
        otro.refresh_from_db()
        self.assertTrue(otro.is_active)

    def test_no_se_desactiva_a_si_misma(self):
        self.client.post(reverse("gestion:usuario_activo", args=[self.jefa.pk]))
        self.jefa.refresh_from_db()
        self.assertTrue(self.jefa.is_active)

    def test_desactivar_impide_ingresar_y_reactivar_lo_devuelve(self):
        url = reverse("gestion:usuario_activo", args=[self.admin.pk])
        self.client.post(url)
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_active)
        self.assertFalse(self.client.login(email="hermana@example.com", password=CLAVE))

        self.client.force_login(self.jefa)
        self.client.post(url)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertTrue(self.client.login(email="hermana@example.com", password=CLAVE))

    def test_desactivar_cierra_la_sesion_abierta(self):
        otra = self.client_class()
        otra.force_login(self.admin)
        self.assertEqual(otra.get(reverse("gestion:pedidos")).status_code, 200)
        self.client.post(reverse("gestion:usuario_activo", args=[self.admin.pk]))
        self.assertEqual(otra.get(reverse("gestion:pedidos")).status_code, 302)  # vuelve a ingresar
