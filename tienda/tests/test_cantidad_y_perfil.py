"""Agregar varias unidades de una vez y guardar los datos de entrega en el perfil:
python manage.py test tienda.tests.test_cantidad_y_perfil"""
from django.urls import reverse

from cuentas.forms import PerfilForm
from tienda.models import Pedido

from .test_tienda import Base


class AgregarVariasUnidadesTests(Base):
    def test_agrega_las_unidades_elegidas(self):
        d = self.agregar(self.filtro, 3).json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["unidades"], 3)
        self.assertIn("3 unidades", d["mensaje"])

    def test_no_pasa_del_stock_y_lo_avisa(self):
        self.agregar(self.filtro, 2)
        d = self.agregar(self.filtro, 5).json()  # solo queda 1 más
        self.assertTrue(d["ok"])
        self.assertEqual(d["unidades"], 3)
        self.assertIn("Solo quedaban 1 unidad", d["mensaje"])
        d = self.agregar(self.filtro, 1).json()
        self.assertFalse(d["ok"])

    def test_cantidad_invalida_agrega_una(self):
        r = self.client.post(reverse("tienda:agregar", args=[self.filtro.pk]), {"cantidad": "abc"},
                             HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.json()["unidades"], 1)

    def test_las_tarjetas_y_la_ficha_tienen_el_selector(self):
        r = self.client.get(reverse("tienda:catalogo"))
        self.assertContains(r, "data-cantidad-mas")
        self.assertContains(r, f'max="{self.filtro.stock}"')
        r = self.client.get(self.filtro.get_absolute_url())
        self.assertContains(r, "data-cantidad-menos")


class DatosDeEntregaTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)
        self.agregar(self.filtro)
        self.comprar()
        self.pedido = Pedido.objects.get()
        self.url = reverse("tienda:pago", args=[self.pedido.pk])

    def test_el_pedido_a_domicilio_guarda_la_direccion_en_el_perfil(self):
        self.client.post(self.url, {"entrega": "domicilio", "direccion": "Calle 10 # 20-30", "ciudad": "Envigado",
                                    "telefono": "3109876543"})
        self.cliente.refresh_from_db()
        self.assertEqual((self.cliente.direccion, self.cliente.ciudad, self.cliente.telefono),
                         ("Calle 10 # 20-30", "Envigado", "3109876543"))

    def test_recoger_en_el_taller_no_borra_la_direccion_guardada(self):
        self.cliente.direccion, self.cliente.ciudad = "Calle 1", "Medellín"
        self.cliente.save()
        self.client.post(self.url, {"entrega": "taller", "telefono": "3001234567"})
        self.cliente.refresh_from_db()
        self.assertEqual((self.cliente.direccion, self.cliente.ciudad), ("Calle 1", "Medellín"))

    def test_el_siguiente_pedido_sale_lleno(self):
        self.cliente.direccion, self.cliente.ciudad = "Calle 1 # 2-3", "Itagüí"
        self.cliente.save()
        r = self.client.get(self.url)
        form = r.context["form"]
        self.assertEqual(form["direccion"].value(), "Calle 1 # 2-3")
        self.assertEqual(form["ciudad"].value(), "Itagüí")
        self.assertEqual(form["telefono"].value(), "3001234567")

    def test_el_perfil_edita_la_direccion_y_es_opcional(self):
        datos = {"first_name": "Ana", "last_name": "Ruiz", "telefono": "3001234567", "direccion": "", "ciudad": ""}
        self.assertTrue(PerfilForm(datos, instance=self.cliente).is_valid())
        datos.update(direccion="Cra 70 # 1-2", ciudad="Medellín")
        self.client.post(reverse("cuentas:perfil"), datos)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.direccion, "Cra 70 # 1-2")

    def test_el_superadmin_ve_la_direccion_en_la_ficha(self):
        from django.contrib.auth import get_user_model

        self.cliente.direccion, self.cliente.ciudad = "Calle 1 # 2-3", "Itagüí"
        self.cliente.save()
        jefa = get_user_model().objects.create_superuser(email="eimy@example.com", password="x", first_name="E")
        self.client.force_login(jefa)
        r = self.client.get(reverse("gestion:usuario", args=[self.cliente.pk]))
        self.assertContains(r, "Calle 1 # 2-3, Itagüí")
