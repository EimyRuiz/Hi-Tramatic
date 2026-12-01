"""El personal no usa las pantallas del cliente, entra directo a su panel,
y el panel va sin el menú del sitio: python manage.py test gestion.tests.test_personal_sitio"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from gestion.roles import asignar_rol
from tienda.models import Categoria, Producto

Usuario = get_user_model()
CLAVE = "Clave-Segura-2026"
FETCH = {"HTTP_X_REQUESTED_WITH": "fetch"}


def crear(email, rol=None, **extra):
    u = Usuario.objects.create_user(email=email, password=CLAVE, first_name="X", **extra)
    if rol:
        asignar_rol(u, rol)
    return u


class PersonalNoActuaComoClienteTests(TestCase):
    def setUp(self):
        cat = Categoria.objects.create(nombre="Filtros")
        self.producto = Producto.objects.create(categoria=cat, nombre="Filtro", slug="filtro", precio_base=10000, stock=5)
        self.personal = [
            crear("hermana@example.com", "administradora"),
            crear("papa@example.com", "supervisor"),
            Usuario.objects.create_superuser(email="eimy@example.com", password=CLAVE, first_name="Eimy"),
        ]

    def test_pantallas_de_cliente_devuelven_al_panel(self):
        urls = [reverse("citas:agendar"), reverse("tienda:carrito"), reverse("cuentas:panel"),
                reverse("cuentas:pedidos"), reverse("cuentas:vehiculos"), reverse("cuentas:perfil")]
        for u in self.personal:
            self.client.force_login(u)
            for url in urls:
                r = self.client.get(url)
                self.assertRedirects(r, reverse("gestion:inicio"), msg_prefix=f"{u.email} {url}")

    def test_no_agrega_al_carrito_ni_compra(self):
        for u in self.personal:
            self.client.force_login(u)
            r = self.client.post(reverse("tienda:agregar", args=[self.producto.pk]), **FETCH)
            self.assertEqual(r.status_code, 403)
            self.assertFalse(r.json()["ok"])
            self.assertNotIn("carrito", self.client.session)
            r = self.client.post(reverse("tienda:comprar"), {"modo": "web"})
            self.assertRedirects(r, reverse("gestion:inicio"))

    def test_el_sitio_no_le_muestra_carrito_ni_agendar(self):
        self.client.force_login(self.personal[0])
        r = self.client.get(reverse("tienda:producto", args=[self.producto.slug]))
        self.assertNotContains(r, reverse("tienda:agregar", args=[self.producto.pk]))
        self.assertNotContains(r, reverse("citas:agendar"))
        self.assertNotContains(r, reverse("tienda:carrito"))
        self.assertContains(r, "Volver al panel")
        self.assertContains(r, reverse("gestion:producto", args=[self.producto.pk]))

    def test_el_cliente_si_puede(self):
        self.client.force_login(crear("cliente@example.com"))
        self.assertEqual(self.client.get(reverse("tienda:carrito")).status_code, 200)
        self.assertEqual(self.client.get(reverse("cuentas:panel")).status_code, 200)
        r = self.client.post(reverse("tienda:agregar", args=[self.producto.pk]), **FETCH)
        self.assertTrue(r.json()["ok"])

    def test_personal_sin_rol_se_trata_como_cliente(self):
        self.client.force_login(crear("raro@example.com", is_staff=True))
        self.assertEqual(self.client.get(reverse("tienda:carrito")).status_code, 200)


class IngresoTests(TestCase):
    def setUp(self):
        self.admin = crear("hermana@example.com", "administradora")
        self.cliente = crear("cliente@example.com")

    def ingresar(self, email, siguiente):
        return self.client.post(reverse("cuentas:login"), {"username": email, "password": CLAVE, "next": siguiente})

    def test_el_personal_entra_directo_a_su_panel(self):
        r = self.ingresar("hermana@example.com", "/tienda/")
        self.assertRedirects(r, reverse("gestion:inicio"), fetch_redirect_response=False)

    def test_el_personal_conserva_un_destino_dentro_del_panel(self):
        r = self.ingresar("hermana@example.com", reverse("gestion:pedidos"))
        self.assertRedirects(r, reverse("gestion:pedidos"), fetch_redirect_response=False)

    def test_el_cliente_vuelve_a_la_pagina_donde_estaba(self):
        r = self.ingresar("cliente@example.com", "/tienda/?q=filtro")
        self.assertRedirects(r, "/tienda/?q=filtro", fetch_redirect_response=False)

    def test_al_registrarse_vuelve_a_la_pagina_donde_estaba(self):
        datos = {"first_name": "Ana", "last_name": "Ruiz", "email": "ana@example.com", "telefono": "3001234567",
                 "password1": CLAVE, "password2": CLAVE, "acepta_datos": "on", "next": "/servicios/"}
        r = self.client.post(reverse("cuentas:registro"), datos)
        self.assertRedirects(r, "/servicios/", fetch_redirect_response=False)

    def test_el_modal_lleva_la_pagina_actual_en_ambos_formularios(self):
        r = self.client.get("/tienda/")
        self.assertContains(r, 'id="modal-cuentas"')
        self.assertContains(r, 'name="next" value="/tienda/"', count=2)

    def test_ingresar_desde_el_modal_responde_json(self):
        r = self.client.post(reverse("cuentas:login"), {"username": "cliente@example.com", "password": CLAVE,
                                                        "next": "/servicios/"}, **FETCH)
        self.assertEqual(r.json(), {"ok": True, "redirect": "/servicios/"})
        r = self.client.post(reverse("cuentas:logout"))
        r = self.client.post(reverse("cuentas:login"), {"username": "cliente@example.com", "password": "mal"}, **FETCH)
        self.assertEqual(r.status_code, 400)
        self.assertIn("html", r.json())

    def test_los_enlaces_de_cuenta_llevan_la_pagina_actual(self):
        r = self.client.get("/tienda/?q=filtro")
        self.assertContains(r, reverse("cuentas:login") + "?next=/tienda/%3Fq%3Dfiltro")


class PanelSinMenuDelSitioTests(TestCase):
    def test_el_panel_no_tiene_el_menu_ni_el_pie_del_sitio(self):
        self.client.force_login(crear("hermana@example.com", "administradora"))
        r = self.client.get(reverse("gestion:inicio"))
        self.assertNotContains(r, 'id="nav-menu"')
        self.assertNotContains(r, '<footer class="pie">')
        self.assertContains(r, "Volver a la tienda")
        self.assertContains(r, reverse("cuentas:logout"))

    def test_botones_de_cuenta_distintos_a_los_enlaces(self):
        r = self.client.get(reverse("tienda:catalogo"))
        self.assertContains(r, 'class="nav-ingresar"')
        self.assertContains(r, 'data-abrir-modal="login"')
