"""Pedidos, ventas y comprobante en PDF: python manage.py test gestion"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.core import mail
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from gestion import ventas
from gestion.roles import asignar_rol
from tienda.carrito import Carrito
from tienda.models import Categoria, Pedido, Producto
from tienda.services import cancelar_pedido, confirmar_pago, crear_pedido, reportar_pago

Usuario = get_user_model()


class Base(TestCase):
    def setUp(self):
        cat = Categoria.objects.create(nombre="Kits")
        self.kit = Producto.objects.create(categoria=cat, nombre="Kit 6T40", referencia="KIT-1", precio_base=500000, stock=10)
        self.filtro = Producto.objects.create(categoria=cat, nombre="Filtro", precio_base=80000, stock=10)
        self.cliente = Usuario.objects.create_user(email="ana@example.com", password="x", first_name="Ana", telefono="3001234567")
        self.otro = Usuario.objects.create_user(email="otro@example.com", password="x")
        self.admin = self.personal("hermana@example.com", "administradora")
        self.supervisor = self.personal("papa@example.com", "supervisor")
        self.pedido = self.comprar(self.cliente, {self.kit: 1, self.filtro: 2})
        mail.outbox.clear()

    def personal(self, email, rol):
        u = Usuario.objects.create_user(email=email, password="x", first_name="X")
        asignar_rol(u, rol)
        return u

    def comprar(self, cliente, productos, canal=Pedido.Canal.WEB):
        req = RequestFactory().get("/")
        req.session = SessionStore()
        carrito = Carrito(req)
        for producto, cantidad in productos.items():
            carrito.agregar(producto, cantidad)
        return crear_pedido(cliente, carrito, canal=canal)

    def url(self, nombre, pedido=None):
        return reverse(f"gestion:{nombre}", args=[(pedido or self.pedido).pk])

    def recargar(self):
        self.pedido.refresh_from_db()
        return self.pedido


class ComprobanteTests(Base):
    def test_cliente_descarga_el_pdf_de_su_pedido_pagado(self):
        confirmar_pago(self.pedido)
        self.client.force_login(self.cliente)
        r = self.client.get(reverse("cuentas:pedido_comprobante", args=[self.pedido.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn(f"pedido-{self.pedido.pk}.pdf", r["Content-Disposition"])
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(b"Comprobante de venta", r.content)  # título del documento
        # el detalle del pedido ofrece la descarga
        self.assertContains(self.client.get(self.pedido.get_absolute_url()), "Descargar comprobante de venta")

    def test_un_cliente_no_descarga_el_de_otro(self):
        confirmar_pago(self.pedido)
        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(reverse("cuentas:pedido_comprobante", args=[self.pedido.pk])).status_code, 404)
        self.assertEqual(self.client.get(self.url("pedido_comprobante")).status_code, 403)

    def test_solo_existe_si_esta_pagado(self):
        self.client.force_login(self.cliente)
        url = reverse("cuentas:pedido_comprobante", args=[self.pedido.pk])
        self.assertEqual(self.client.get(url).status_code, 404)  # pendiente
        self.assertNotContains(self.client.get(self.pedido.get_absolute_url()), "Descargar comprobante")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url("pedido_comprobante")).status_code, 404)
        confirmar_pago(self.pedido)
        cancelar_pedido(self.pedido)  # pagado y luego cancelado
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_administradora_descarga_y_supervisor_solo_ve(self):
        confirmar_pago(self.pedido)
        self.client.force_login(self.admin)
        r = self.client.get(self.url("pedido_comprobante") + "?descargar=1")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertContains(self.client.get(self.url("pedido")), "Descargar PDF")

        self.client.force_login(self.supervisor)
        r = self.client.get(self.url("pedido_comprobante"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("inline", r["Content-Disposition"])
        self.assertEqual(self.client.get(self.url("pedido_comprobante") + "?descargar=1").status_code, 403)
        r = self.client.get(self.url("pedido"))
        self.assertContains(r, "Ver comprobante")
        self.assertNotContains(r, "Descargar PDF")


class ListaTests(Base):
    def setUp(self):
        super().setUp()
        self.wa = self.comprar(self.otro, {self.filtro: 1}, canal=Pedido.Canal.WHATSAPP)
        reportar_pago(self.wa)
        self.cancelado = cancelar_pedido(self.comprar(self.otro, {self.kit: 1}))
        self.client.force_login(self.supervisor)

    def pks(self, **filtros):
        r = self.client.get(reverse("gestion:pedidos"), filtros)
        return {p.pk for p in r.context["pagina"].object_list}, r.context["total_filtrado"]

    def test_filtros(self):
        self.assertEqual(self.pks(canal="whatsapp")[0], {self.wa.pk})
        self.assertEqual(self.pks(estado="revision")[0], {self.wa.pk})
        self.assertEqual(self.pks(estado="cancelado")[0], {self.cancelado.pk})
        self.assertEqual(self.pks(q=f"#{self.pedido.pk}")[0], {self.pedido.pk})
        self.assertEqual(self.pks(q="ana@")[0], {self.pedido.pk})
        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.pks(desde=manana)[0], set())

    def test_total_no_cuenta_los_cancelados(self):
        _, total = self.pks()
        self.assertEqual(total, self.pedido.total + self.wa.total)


class AccionesTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_confirmar_pago_y_avisar(self):
        self.client.post(self.url("pedido_confirmar"))
        p = self.recargar()
        self.assertEqual(p.estado, Pedido.Estado.PAGADO)
        self.assertIsNotNone(p.pagado_en)
        self.assertIn("Pagado", mail.outbox[0].subject)

    def test_rechazar_pago_con_motivo(self):
        reportar_pago(self.pedido)
        self.client.post(self.url("pedido_rechazar"), {"motivo": "No llegó la transferencia"})
        p = self.recargar()
        self.assertFalse(p.pago_en_revision)
        self.assertEqual(p.nota_taller, "No llegó la transferencia")
        self.assertGreater(p.vence_en, timezone.now())
        self.assertIn("No llegó la transferencia", mail.outbox[0].body)

    def test_enviado_exige_guia_y_la_envia_al_cliente(self):
        confirmar_pago(self.pedido)
        r = self.client.post(self.url("pedido_estado"), {"estado": "enviado", "guia": ""}, follow=True)
        self.assertContains(r, "escribe el número de guía")
        self.assertEqual(self.recargar().estado, Pedido.Estado.PAGADO)
        self.client.post(self.url("pedido_estado"), {"estado": "enviado", "guia": "TCC-777", "transportadora": "TCC"})
        p = self.recargar()
        self.assertEqual((p.estado, p.guia), (Pedido.Estado.ENVIADO, "TCC-777"))
        self.assertIn("TCC TCC-777", mail.outbox[-1].body)

    def test_no_salta_pasos_ni_marca_pagado_por_estado(self):
        r = self.client.post(self.url("pedido_estado"), {"estado": "entregado"}, follow=True)
        self.assertContains(r, "No se puede pasar")
        self.client.post(self.url("pedido_estado"), {"estado": "pagado"})
        self.assertEqual(self.recargar().estado, Pedido.Estado.PENDIENTE)

    def test_guardar_guia_sin_cambiar_estado_no_envia_correo(self):
        self.client.post(self.url("pedido_envio"), {"guia": "123", "transportadora": "Servientrega", "nota_taller": "Sale mañana"})
        p = self.recargar()
        self.assertEqual((p.guia, p.transportadora, p.nota_taller, p.estado), ("123", "Servientrega", "Sale mañana", "pendiente"))
        self.assertEqual(len(mail.outbox), 0)

    def test_cancelar_devuelve_stock_y_avisa(self):
        self.client.post(self.url("pedido_cancelar"), {"motivo": "Sin repuesto"})
        p = self.recargar()
        self.assertEqual((p.estado, p.nota_taller), (Pedido.Estado.CANCELADO, "Sin repuesto"))
        self.kit.refresh_from_db()
        self.assertEqual(self.kit.stock, 10)
        self.assertIn("Sin repuesto", mail.outbox[0].body)


class PermisosPedidosTests(Base):
    def test_supervisor_ve_pero_todo_cambio_da_403(self):
        reportar_pago(self.pedido)
        self.client.force_login(self.supervisor)
        r = self.client.get(self.url("pedido"))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Confirmar pago")
        codigos = [self.client.post(self.url(n), datos).status_code for n, datos in (
            ("pedido_confirmar", {}), ("pedido_rechazar", {}), ("pedido_estado", {"estado": "preparando"}),
            ("pedido_envio", {"guia": "X"}), ("pedido_cancelar", {}),
        )]
        self.assertEqual(codigos, [403] * 5)
        p = self.recargar()
        self.assertEqual((p.estado, p.guia), (Pedido.Estado.PENDIENTE, ""))
        self.assertTrue(p.pago_en_revision)
        self.assertEqual(len(mail.outbox), 0)

    def test_cliente_recibe_403(self):
        self.client.force_login(self.cliente)
        for url in (reverse("gestion:pedidos"), self.url("pedido"), reverse("gestion:ventas")):
            self.assertEqual(self.client.get(url).status_code, 403, url)


class VentasTests(Base):
    def test_periodos(self):
        hoy = date(2026, 1, 14)  # miércoles
        self.assertEqual(ventas.rango("hoy", hoy), (hoy, hoy))
        self.assertEqual(ventas.rango("semana", hoy), (date(2026, 1, 12), hoy))
        self.assertEqual(ventas.rango("mes", hoy), (date(2026, 1, 1), hoy))
        self.assertEqual(ventas.rango("mes_anterior", hoy), (date(2025, 12, 1), date(2025, 12, 31)))
        self.assertEqual(ventas.rango("rango", hoy, date(2026, 1, 9), date(2026, 1, 2)), (date(2026, 1, 2), date(2026, 1, 9)))

    def test_totales_por_canal_dia_y_productos(self):
        confirmar_pago(self.pedido)
        wa = self.comprar(self.otro, {self.kit: 1}, canal=Pedido.Canal.WHATSAPP)
        confirmar_pago(wa)
        self.comprar(self.otro, {self.filtro: 5})  # sin pagar: no cuenta
        hoy = timezone.localdate()
        r = ventas.resumen(hoy, hoy)
        self.assertEqual(r["pedidos"], 2)
        self.assertEqual(r["total"], self.pedido.total + wa.total)
        self.assertEqual(r["subtotal"] + r["iva"], r["total"])
        canales = {c["nombre"]: c["pedidos"] for c in r["por_canal"]}
        self.assertEqual(canales, {"Web": 1, "WhatsApp": 1})
        self.assertEqual(r["dias"][0]["total"], r["total"])
        self.assertEqual(r["productos"][0]["nombre"], "Kit 6T40")
        self.assertEqual(r["productos"][0]["unidades"], 2)

    def test_pantalla_para_supervisor(self):
        confirmar_pago(self.pedido)
        self.client.force_login(self.supervisor)
        r = self.client.get(reverse("gestion:ventas"), {"periodo": "hoy"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Kit 6T40")
        self.assertEqual(r.context["r"]["pedidos"], 1)
