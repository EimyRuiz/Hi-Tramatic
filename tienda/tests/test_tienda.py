"""Pruebas de la tienda: python manage.py test tienda"""
from datetime import timedelta
from urllib.parse import unquote

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from tienda.admin import PedidoAdmin
from tienda.models import Categoria, Pedido, Producto, base_desde_total, calcular_iva
from tienda.services import (
    CambioNoPermitido, cambiar_estado, cancelar_pedido, confirmar_pago, rechazar_pago, reportar_pago,
)
from tienda.templatetags.tienda_extras import pesos

Usuario = get_user_model()
FETCH = {"HTTP_X_REQUESTED_WITH": "fetch"}


def nuevo_cliente(email="ana@example.com"):
    return Usuario.objects.create_user(
        email=email, password="Clave-Segura-2026", first_name="Ana", telefono="3001234567"
    )


class Base(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre="Filtros")
        # 80.000 + 19 % = 95.200 ; 500.000 + 19 % = 595.000
        self.filtro = Producto.objects.create(categoria=self.cat, nombre="Filtro 6T40", precio_base=80000, stock=3)
        self.kit = Producto.objects.create(categoria=self.cat, nombre="Kit A4CF", precio_base=500000, stock=1)
        self.modulo = Producto.objects.create(categoria=self.cat, nombre="Módulo TCM", precio_base=None, stock=0)
        self.cliente = nuevo_cliente()

    def agregar(self, producto, cantidad=1):
        return self.client.post(reverse("tienda:agregar", args=[producto.pk]), {"cantidad": cantidad}, **FETCH)

    def comprar(self, modo="web"):
        return self.client.post(reverse("tienda:comprar"), {"modo": modo})

    def stock(self, producto):
        producto.refresh_from_db()
        return producto.stock

    def vencer(self, pedido):
        Pedido.objects.filter(pk=pedido.pk).update(vence_en=timezone.now() - timedelta(seconds=1))


class PreciosTests(Base):
    def test_base_mas_iva(self):
        self.assertEqual(self.filtro.iva, 15200)
        self.assertEqual(self.filtro.precio, 95200)
        self.assertEqual(calcular_iva(79832, 19), 15168)
        self.assertEqual(base_desde_total(95000, 19), 79832)
        self.assertEqual(pesos(1250000), "$ 1.250.000")

    def test_pedido_guarda_base_iva_y_total(self):
        self.client.force_login(self.cliente)
        self.agregar(self.filtro, 2)
        self.comprar()
        p = Pedido.objects.get()
        self.assertEqual((p.subtotal, p.iva, p.total), (160000, 30400, 190400))
        item = p.items.get()
        self.assertEqual((item.precio_base_unitario, item.iva_unitario, item.precio_unitario), (80000, 15200, 95200))


class CatalogoTests(Base):
    def test_busqueda_y_categoria(self):
        r = self.client.get(reverse("tienda:catalogo"), {"q": "6t40"})
        self.assertContains(r, "Filtro 6T40")
        self.assertNotContains(r, "Kit A4CF")
        r = self.client.get(reverse("tienda:catalogo"), {"categoria": self.cat.slug})
        self.assertContains(r, "Precio a consultar")

    def test_producto_inactivo_no_se_ve(self):
        self.kit.activo = False
        self.kit.save()
        self.assertEqual(self.client.get(self.kit.get_absolute_url()).status_code, 404)


class CarritoTests(Base):
    def test_agregar_cambiar_quitar_y_total(self):
        self.agregar(self.filtro)
        self.agregar(self.kit)
        self.client.post(reverse("tienda:actualizar", args=[self.filtro.pk]), {"cantidad": 2})
        r = self.client.get(reverse("tienda:carrito"))
        self.assertEqual(r.context["total"], 2 * 95200 + 595000)
        self.assertEqual(r.context["iva"], 2 * 15200 + 95000)
        self.client.post(reverse("tienda:quitar", args=[self.kit.pk]))
        r = self.client.get(reverse("tienda:carrito"))
        self.assertEqual(r.context["total"], 2 * 95200)
        self.assertEqual(self.client.session["carrito"], {str(self.filtro.pk): 2})

    def test_respeta_el_stock(self):
        self.assertEqual(self.agregar(self.filtro, 10).json()["unidades"], 3)
        self.assertFalse(self.agregar(self.filtro).json()["ok"])

    def test_sin_precio_no_entra(self):
        d = self.agregar(self.modulo).json()
        self.assertFalse(d["ok"])
        self.assertEqual(d["unidades"], 0)

    def test_solo_dos_botones_y_exige_sesion(self):
        self.agregar(self.filtro)
        r = self.client.get(reverse("tienda:carrito"))
        self.assertContains(r, "Pagar")
        self.assertContains(r, "Comprar por WhatsApp")
        r = self.comprar()
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("cuentas:login"), r.url)
        self.assertFalse(Pedido.objects.exists())


class CompraTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)

    def test_pagar_crea_pedido_pendiente_y_reserva_stock(self):
        self.agregar(self.filtro, 2)
        r = self.comprar("web")
        p = Pedido.objects.get()
        self.assertRedirects(r, reverse("tienda:pago", args=[p.pk]))
        self.assertEqual((p.estado, p.canal), (Pedido.Estado.PENDIENTE, Pedido.Canal.WEB))
        self.assertAlmostEqual(p.vence_en, timezone.now() + timedelta(minutes=20), delta=timedelta(seconds=30))
        self.assertEqual(self.stock(self.filtro), 1)
        self.assertEqual(self.client.session["carrito"], {})
        self.assertEqual(len(mail.outbox), 2)  # al cliente y al taller
        r = self.client.get(r.url)
        self.assertContains(r, "Paga tu pedido")
        self.assertContains(r, "Ya pagué")
        self.assertGreater(r.context["segundos"], 19 * 60)

    def test_whatsapp_descuenta_stock_y_abre_chat_con_el_pedido(self):
        self.agregar(self.kit)
        r = self.comprar("whatsapp")
        p = Pedido.objects.get()
        self.assertEqual(p.canal, Pedido.Canal.WHATSAPP)
        self.assertEqual(self.stock(self.kit), 0)
        self.assertAlmostEqual(p.vence_en, timezone.now() + timedelta(hours=24), delta=timedelta(seconds=30))
        r = self.client.get(r.url)
        enlace = r.context["enlace_compra"]
        self.assertTrue(enlace.startswith("https://wa.me/573124819039?text="))
        texto = unquote(enlace)
        self.assertIn(f"Pedido #{p.pk}", texto)
        self.assertIn("1 x Kit A4CF", texto)
        self.assertIn("$ 595.000", texto)

    def test_ya_pague_detiene_el_vencimiento(self):
        self.agregar(self.filtro)
        self.comprar()
        p = Pedido.objects.get()
        datos = {"entrega": "taller", "telefono": "3001234567"}
        self.client.post(reverse("tienda:pago", args=[p.pk]), datos)
        p.refresh_from_db()
        self.assertTrue(p.pago_en_revision)
        self.vencer(p)
        call_command("cancelar_pedidos_vencidos")
        p.refresh_from_db()
        self.assertEqual(p.estado, Pedido.Estado.PENDIENTE)
        self.assertEqual(self.stock(self.filtro), 2)

    def test_envio_a_domicilio_pide_direccion(self):
        self.agregar(self.filtro)
        self.comprar()
        p = Pedido.objects.get()
        r = self.client.post(reverse("tienda:pago", args=[p.pk]), {"entrega": "domicilio", "telefono": "3001234567"})
        self.assertContains(r, "Escribe este dato para el envío.")
        p.refresh_from_db()
        self.assertIsNone(p.pago_reportado_en)

    def test_si_se_agota_no_crea_pedido(self):
        self.agregar(self.kit)
        Producto.objects.filter(pk=self.kit.pk).update(stock=0)
        session = self.client.session
        session["carrito"] = {str(self.kit.pk): 1}
        session.save()
        from tienda.carrito import Carrito
        from tienda.services import SinStock, crear_pedido

        req = RequestFactory().get("/")
        req.session = self.client.session
        with self.assertRaises(SinStock):
            crear_pedido(self.cliente, Carrito(req))
        self.assertFalse(Pedido.objects.exists())


class VencimientoTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)
        self.agregar(self.filtro, 2)
        self.comprar()
        self.pedido = Pedido.objects.get()

    def test_comando_libera_stock_y_al_volver_los_productos_estan_en_el_carrito(self):
        self.vencer(self.pedido)
        call_command("cancelar_pedidos_vencidos")
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CANCELADO)
        self.assertTrue(self.pedido.vencido)
        self.assertEqual(self.stock(self.filtro), 3)
        # El cliente abre la tienda: los productos vuelven a su carrito (una sola vez).
        r = self.client.get(reverse("tienda:carrito"))
        self.assertEqual(self.client.session["carrito"], {str(self.filtro.pk): 2})
        self.assertContains(r, "venció sin pago")
        self.client.get(reverse("tienda:carrito"))
        self.assertEqual(self.client.session["carrito"], {str(self.filtro.pk): 2})

    def test_al_abrir_su_cuenta_se_cancela_sin_esperar_el_cron(self):
        self.vencer(self.pedido)
        r = self.client.get(reverse("cuentas:pedidos"))
        self.assertContains(r, "venció el tiempo de pago")
        self.assertEqual(self.stock(self.filtro), 3)
        # Para terminar hay que pulsar «Pagar» otra vez: es un pedido nuevo.
        self.comprar()
        self.assertEqual(Pedido.objects.count(), 2)
        self.assertEqual(self.stock(self.filtro), 1)

    def test_un_pedido_pagado_no_vence(self):
        self.assertIsNone(confirmar_pago(self.pedido).vence_en)
        self.vencer(self.pedido)  # aunque tuviera fecha vieja
        call_command("cancelar_pedidos_vencidos")
        self.client.get(reverse("cuentas:pedidos"))
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.PAGADO)
        with self.assertRaises(CambioNoPermitido):
            cancelar_pedido(self.pedido, vencido=True)

    def test_no_vencido_sigue_vigente(self):
        call_command("cancelar_pedidos_vencidos")
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.PENDIENTE)

    @override_settings(PEDIDO_MINUTOS_PAGO=5)
    def test_rechazar_pago_da_un_plazo_nuevo(self):
        reportar_pago(self.pedido)
        p = rechazar_pago(self.pedido, "No llegó")
        self.assertFalse(p.pago_en_revision)
        self.assertAlmostEqual(p.vence_en, timezone.now() + timedelta(minutes=5), delta=timedelta(seconds=30))
        self.assertEqual(p.nota_taller, "No llegó")


class EstadosTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)
        self.agregar(self.filtro, 2)
        self.comprar()
        self.pedido = Pedido.objects.get()

    def test_flujo_completo_con_guia(self):
        p = confirmar_pago(self.pedido)
        self.assertIsNotNone(p.pagado_en)
        p = cambiar_estado(p, Pedido.Estado.PREPARANDO)
        with self.assertRaises(CambioNoPermitido):
            cambiar_estado(p, Pedido.Estado.ENVIADO)  # sin guía
        p = cambiar_estado(p, Pedido.Estado.ENVIADO, guia="TCC123456")
        self.assertEqual((p.transportadora, p.guia), ("TCC", "TCC123456"))
        p = cambiar_estado(p, Pedido.Estado.ENTREGADO)
        self.assertEqual(p.estado, Pedido.Estado.ENTREGADO)
        with self.assertRaises(CambioNoPermitido):
            cancelar_pedido(p)

    def test_no_se_salta_el_pago(self):
        with self.assertRaises(CambioNoPermitido):
            cambiar_estado(self.pedido, Pedido.Estado.ENVIADO, guia="X")

    def test_cancelar_devuelve_stock_una_sola_vez(self):
        cancelar_pedido(self.pedido)
        cancelar_pedido(self.pedido)
        self.assertEqual(self.stock(self.filtro), 3)

    def test_admin_cancela_por_el_servicio_y_avisa(self):
        mail.outbox.clear()
        admin = PedidoAdmin(Pedido, AdminSite())
        request = RequestFactory().post("/")
        request.user = Usuario.objects.create_superuser(email="taller@example.com", password="x")
        request.session, request._messages = {}, _Mensajes()
        Formulario = admin.get_form(request, self.pedido, change=True)
        datos = {f: getattr(self.pedido, f) for f in Formulario.base_fields}
        datos["estado"] = Pedido.Estado.CANCELADO
        form = Formulario(datos, instance=self.pedido)
        self.assertTrue(form.is_valid(), form.errors)
        admin.save_model(request, form.save(commit=False), form, change=True)
        self.assertEqual(self.stock(self.filtro), 3)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Cancelado", mail.outbox[0].subject)


class PanelClienteTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)
        self.agregar(self.filtro)
        self.comprar()
        self.agregar(self.kit)
        self.comprar("whatsapp")
        self.p1, self.p2 = Pedido.objects.order_by("pk")

    def test_lista_enumerada_con_boton_de_whatsapp_por_pedido(self):
        r = self.client.get(reverse("cuentas:pedidos"))
        for p in (self.p1, self.p2):
            self.assertContains(r, f"Pedido #{p.pk}")
            self.assertContains(r, reverse("cuentas:pedido_whatsapp", args=[p.pk]))
        self.assertContains(r, "Preguntar por el estado de mi pedido")

    def test_enlace_de_whatsapp_lleva_el_pedido_elegido(self):
        r = self.client.get(reverse("cuentas:pedido_whatsapp", args=[self.p2.pk]))
        texto = unquote(r.url)
        self.assertTrue(r.url.startswith("https://wa.me/573124819039?text="))
        self.assertIn(f"pedido #{self.p2.pk}", texto)
        self.assertIn("Estado: Pendiente de pago", texto)
        self.assertIn("$ 595.000", texto)
        self.assertNotIn(f"#{self.p1.pk}.", texto)

    def test_con_varios_pedidos_pide_elegir(self):
        r = self.client.get(reverse("cuentas:preguntar_pedido"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, f"Pedido #{self.p1.pk}")
        self.assertContains(r, f"Pedido #{self.p2.pk}")

    def test_con_un_pedido_va_directo(self):
        self.p2.delete()
        r = self.client.get(reverse("cuentas:preguntar_pedido"))
        self.assertRedirects(r, reverse("cuentas:pedido_whatsapp", args=[self.p1.pk]), fetch_redirect_response=False)

    def test_detalle_muestra_base_iva_total_y_guia(self):
        confirmar_pago(self.p1)
        cambiar_estado(self.p1, Pedido.Estado.ENVIADO, guia="TCC-999")
        r = self.client.get(self.p1.get_absolute_url())
        self.assertContains(r, "TCC · TCC-999")
        self.assertContains(r, "Subtotal sin IVA")
        self.assertContains(r, "Preguntar por mi pedido por WhatsApp")

    def test_pago_confirmado_ofrece_whatsapp_sin_abrirlo_solo(self):
        confirmar_pago(self.p1)
        r = self.client.get(reverse("tienda:pago", args=[self.p1.pk]))
        self.assertContains(r, "Pago confirmado")
        self.assertContains(r, "Preguntar por mi pedido por WhatsApp")
        self.assertFalse(r.context["abrir_whatsapp"])

    def test_otro_cliente_no_ve_ni_pregunta_por_mis_pedidos(self):
        otro = nuevo_cliente("otro@example.com")
        self.client.force_login(otro)
        for nombre in ("cuentas:pedido", "cuentas:pedido_whatsapp", "tienda:pago"):
            self.assertEqual(self.client.get(reverse(nombre, args=[self.p1.pk])).status_code, 404, nombre)
        self.assertEqual(self.client.post(reverse("tienda:ya_pague", args=[self.p2.pk])).status_code, 404)
        r = self.client.get(reverse("cuentas:pedidos"))
        self.assertNotContains(r, f"Pedido #{self.p1.pk}")
        r = self.client.get(reverse("cuentas:preguntar_pedido"))
        self.assertNotContains(r, f"#{self.p1.pk}")


class VehiculosTests(TestCase):
    def setUp(self):
        self.cliente = nuevo_cliente()
        self.client.force_login(self.cliente)

    def test_agregar_editar_y_borrar(self):
        self.client.post(reverse("cuentas:vehiculo_nuevo"), {"marca": "Chevrolet", "modelo": "Cruze", "anio": 2016, "placa": "abc-123"})
        v = self.cliente.vehiculos.get()
        self.assertEqual(v.placa, "ABC123")
        self.client.post(reverse("cuentas:vehiculo_editar", args=[v.pk]), {"marca": "Chevrolet", "modelo": "Cruze LT", "anio": 2016})
        v.refresh_from_db()
        self.assertEqual(v.modelo, "Cruze LT")
        self.client.post(reverse("cuentas:vehiculo_borrar", args=[v.pk]))
        self.assertFalse(self.cliente.vehiculos.exists())

    def test_no_edita_vehiculos_de_otro(self):
        otro = nuevo_cliente("otro@example.com")
        v = otro.vehiculos.create(marca="Kia", modelo="Rio", anio=2015)
        self.assertEqual(self.client.get(reverse("cuentas:vehiculo_editar", args=[v.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("cuentas:vehiculo_borrar", args=[v.pk])).status_code, 404)


class _Mensajes(list):
    def add(self, level, message, extra_tags=""):
        self.append(message)
