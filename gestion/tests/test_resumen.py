"""Cifras del Resumen: python manage.py test gestion"""
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from citas.models import Cita
from gestion import resumen
from gestion.roles import asignar_rol
from tienda.models import Categoria, Pedido, Producto

Usuario = get_user_model()
HOY = date(2026, 11, 18)  # miércoles


def momento(fecha, hora=10):
    return timezone.make_aware(datetime.combine(fecha, time(hora)))


class Datos(TestCase):
    def setUp(self):
        self.cliente = Usuario.objects.create_user(email="cliente@example.com", password="x", first_name="Ana")
        self.vehiculo = self.cliente.vehiculos.create(marca="Chevrolet", modelo="Cruze", anio=2016)

    def cita(self, fecha, hora=9, estado=Cita.Estado.CONFIRMADA):
        # Un carro distinto por cita: un mismo vehículo no puede tener dos citas activas el mismo día.
        vehiculo = self.cliente.vehiculos.create(marca="Chevrolet", modelo="Cruze", anio=2000 + Cita.objects.count())
        return Cita.objects.create(
            cliente=self.cliente, vehiculo=vehiculo, fecha=fecha, hora=time(hora), falla="Golpe", estado=estado
        )

    def pedido(self, estado=Pedido.Estado.PENDIENTE, pagado=None, total=119000, reportado=False):
        p = Pedido.objects.create(
            cliente=self.cliente, estado=estado, subtotal=round(total / 1.19), total=total,
            iva=total - round(total / 1.19), pagado_en=pagado,
            pago_reportado_en=timezone.now() if reportado else None,
        )
        return p


class CitasResumenTests(Datos):
    def test_citas_de_hoy_sin_canceladas_y_en_orden(self):
        self.cita(HOY, 15)
        self.cita(HOY, 8)
        self.cita(HOY, 11, Cita.Estado.CANCELADA)
        self.cita(HOY + timedelta(days=1))
        self.assertEqual([c.hora.hour for c in resumen.citas_hoy(HOY)], [8, 15])

    def test_semana_de_lunes_a_domingo(self):
        self.cita(date(2026, 11, 16))          # lunes
        self.cita(date(2026, 11, 16), 10)
        self.cita(date(2026, 11, 21))          # sábado
        self.cita(date(2026, 11, 15))          # domingo anterior: fuera
        self.cita(date(2026, 11, 23))          # lunes siguiente: fuera
        s = resumen.citas_semana(HOY)
        self.assertEqual([d["n"] for d in s["dias"]], [2, 0, 0, 0, 0, 1, 0])
        self.assertEqual(s["total"], 3)
        self.assertTrue(s["dias"][2]["hoy"])
        self.assertTrue(s["dias"][0]["pasado"])


class VentasTests(Datos):
    def test_solo_cuenta_pagados_no_cancelados_del_mes(self):
        self.pedido(Pedido.Estado.PAGADO, momento(date(2026, 11, 2)), total=119000)
        self.pedido(Pedido.Estado.ENTREGADO, momento(date(2026, 11, 18), 8), total=238000)
        self.pedido(Pedido.Estado.CANCELADO, momento(date(2026, 11, 5)), total=999000)  # pagado y cancelado
        self.pedido(Pedido.Estado.PENDIENTE, None, total=500000)                          # sin pagar
        self.pedido(Pedido.Estado.PAGADO, momento(date(2026, 10, 30)), total=777000)    # otro mes
        v = resumen.ventas_mes(HOY)
        self.assertEqual((v["total"], v["pedidos"]), (357000, 2))
        self.assertEqual(v["subtotal"] + v["iva"], v["total"])
        self.assertEqual(v["promedio"], 178500)
        self.assertEqual(v["mes"], "noviembre 2026")

    def test_compara_con_los_mismos_dias_del_mes_anterior(self):
        self.pedido(Pedido.Estado.PAGADO, momento(date(2026, 11, 3)), total=150000)
        self.pedido(Pedido.Estado.PAGADO, momento(date(2026, 10, 10)), total=100000)  # dentro del 1 al 18
        self.pedido(Pedido.Estado.PAGADO, momento(date(2026, 10, 25)), total=900000)  # después del 18: fuera
        v = resumen.ventas_mes(HOY)
        self.assertEqual(v["anterior"]["total"], 100000)
        self.assertEqual((v["cambio"], v["cambio_abs"]), (50, 50))
        self.assertEqual(v["mes_anterior"], "octubre")

    def test_sin_ventas_anteriores_no_inventa_porcentaje(self):
        self.pedido(Pedido.Estado.PAGADO, momento(date(2026, 11, 3)))
        self.assertIsNone(resumen.ventas_mes(HOY)["cambio"])

    def test_enero_compara_con_diciembre(self):
        self.pedido(Pedido.Estado.PAGADO, momento(date(2025, 12, 3)), total=100000)
        v = resumen.ventas_mes(date(2026, 1, 10))
        self.assertEqual((v["anterior"]["total"], v["mes_anterior"]), (100000, "diciembre"))


class PedidosYStockTests(Datos):
    def test_pedidos_por_atender(self):
        revisar = self.pedido(reportado=True)
        pagado = self.pedido(Pedido.Estado.PAGADO, timezone.now())
        preparando = self.pedido(Pedido.Estado.PREPARANDO, timezone.now())
        self.pedido()                                    # esperando pago: aparte
        self.pedido(Pedido.Estado.ENVIADO, timezone.now())  # ya despachado: no
        r = resumen.pedidos_por_atender()
        self.assertEqual({p.pk for p in r["lista"]}, {revisar.pk, pagado.pk, preparando.pk})
        self.assertEqual((r["total"], r["esperando_pago"]), (3, 1))

    def test_stock_bajo(self):
        cat = Categoria.objects.create(nombre="Filtros")
        crear = lambda nombre, **kw: Producto.objects.create(categoria=cat, nombre=nombre, precio_base=kw.pop("precio_base", 1000), **kw)
        agotado = crear("Agotado", stock=0, stock_minimo=2)
        justo = crear("Justo", stock=2, stock_minimo=2)
        crear("Suficiente", stock=3, stock_minimo=2)
        crear("Oculto", stock=0, activo=False)
        crear("A consultar", stock=0, precio_base=None)
        r = resumen.stock_bajo()
        self.assertEqual([p.pk for p in r["lista"]], [agotado.pk, justo.pk])
        self.assertEqual((r["total"], r["agotados"]), (2, 1))


class PantallaResumenTests(Datos):
    def setUp(self):
        super().setUp()
        hoy = timezone.localdate()
        self.cita(hoy)
        self.pedido(Pedido.Estado.PAGADO, timezone.now(), total=119000)
        cat = Categoria.objects.create(nombre="Filtros")
        Producto.objects.create(categoria=cat, nombre="Filtro casi agotado", precio_base=1000, stock=1)

    def entrar(self, rol):
        u = Usuario.objects.create_user(email=f"{rol}@example.com", password="x", first_name=rol)
        asignar_rol(u, rol)
        self.client.force_login(u)
        return self.client.get(reverse("gestion:inicio"))

    def test_administradora_ve_todos_los_bloques(self):
        r = self.entrar("administradora")
        for texto in ("Citas hoy", "Pedidos por atender", "Ventas de", "Stock bajo", "Filtro casi agotado", "$ 119.000", "Ana"):
            self.assertContains(r, texto)

    def test_supervisor_ve_lo_mismo_en_solo_lectura(self):
        r = self.entrar("supervisor")
        for texto in ("Citas hoy", "Ventas de", "Stock bajo", "Solo lectura"):
            self.assertContains(r, texto)

    def test_cada_bloque_exige_su_permiso(self):
        u = Usuario.objects.create_user(email="limitado@example.com", password="x", is_staff=True)
        u.user_permissions.add(Permission.objects.get(codename="acceder"), Permission.objects.get(codename="view_cita"))
        self.client.force_login(u)
        r = self.client.get(reverse("gestion:inicio"))
        self.assertContains(r, "Citas hoy")
        for texto in ("Pedidos por atender", "Ventas de", "Stock bajo", "$ 119.000"):
            self.assertNotContains(r, texto)

    def test_cliente_recibe_403(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(reverse("gestion:inicio")).status_code, 403)
