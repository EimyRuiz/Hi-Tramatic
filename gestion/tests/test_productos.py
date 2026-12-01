"""Productos, categorías e inventario en el panel: python manage.py test gestion"""
import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from gestion.roles import asignar_rol
from tienda import inventario
from tienda.carrito import Carrito
from tienda.models import Categoria, Compatibilidad, MovimientoInventario, Pedido, Producto, calcular_iva
from tienda.services import cancelar_pedido, crear_pedido

Usuario = get_user_model()
MEDIA = tempfile.mkdtemp()
Mov = MovimientoInventario.Motivo


def png(nombre="foto.png", tam=(20, 20)):
    buf = BytesIO()
    Image.new("RGB", tam, (155, 4, 38)).save(buf, "PNG")
    return SimpleUploadedFile(nombre, buf.getvalue(), content_type="image/png")


def datos_producto(categoria, **extra):
    """POST completo del formulario de producto, con los dos grupos de filas vacíos."""
    datos = {
        "categoria": categoria.pk, "nombre": "Kit 6T40", "referencia": "KIT-6T40", "marca": "Transtec",
        "descripcion": "", "compatibilidad": "", "precio_venta": "95.000", "iva_porcentaje": 19,
        "stock_inicial": 4, "stock_minimo": 2, "activo": "on",
        "compat-TOTAL_FORMS": 3, "compat-INITIAL_FORMS": 0, "compat-MIN_NUM_FORMS": 0, "compat-MAX_NUM_FORMS": 1000,
        "fotos-TOTAL_FORMS": 2, "fotos-INITIAL_FORMS": 0, "fotos-MIN_NUM_FORMS": 0, "fotos-MAX_NUM_FORMS": 6,
    }
    datos.update(extra)
    return datos


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.cat = Categoria.objects.create(nombre="Kits")
        self.producto = Producto.objects.create(categoria=self.cat, nombre="Filtro 6T40", precio_base=80000, stock=5)
        self.admin = self.personal("hermana@example.com", "administradora")
        self.supervisor = self.personal("papa@example.com", "supervisor")
        self.cliente = Usuario.objects.create_user(email="cliente@example.com", password="x", telefono="3001234567")

    def personal(self, email, rol):
        u = Usuario.objects.create_user(email=email, password="x", first_name="X")
        asignar_rol(u, rol)
        return u

    def url(self, nombre, producto=None):
        return reverse(f"gestion:{nombre}", args=[(producto or self.producto).pk])

    def stock(self, producto=None):
        p = producto or self.producto
        p.refresh_from_db()
        return p.stock


class PrecioTests(Base):
    def test_precio_con_iva_siempre_cuadra_exacto(self):
        p = Producto(categoria=self.cat, nombre="X")
        for total in list(range(1000, 300001, 100)) + [119, 1300, 95000, 1450000]:
            p.fijar_precio(total, 19)
            self.assertEqual(p.precio_base + p.iva, total, total)
            self.assertLessEqual(abs(p.iva - calcular_iva(p.precio_base, 19)), 1, total)

    def test_exento_y_a_consultar(self):
        p = Producto(categoria=self.cat, nombre="X")
        p.fijar_precio(50000, 0)
        self.assertEqual((p.precio_base, p.iva), (50000, 0))
        p.fijar_precio(None, 19)
        self.assertIsNone(p.precio)


class CrearEditarTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_crear_con_precio_compatibilidad_y_stock_inicial(self):
        datos = datos_producto(self.cat, **{
            "compat-0-marca": "Chevrolet", "compat-0-modelo": "Cruze", "compat-0-anio_desde": 2011,
            "compat-0-anio_hasta": 2016, "compat-0-caja": "6T40",
            "compat-1-marca": "Chevrolet", "compat-1-modelo": "Sonic",
        })
        r = self.client.post(reverse("gestion:producto_nuevo"), datos)
        p = Producto.objects.get(referencia="KIT-6T40")
        self.assertRedirects(r, self.url("producto", p))
        self.assertEqual((p.precio, p.precio_base, p.iva, p.stock), (95000, 79832, 15168, 4))
        self.assertEqual([str(c) for c in p.compatibles.all()], ["Chevrolet Cruze 2011–2016 (6T40)", "Chevrolet Sonic"])
        mov = p.movimientos.get()
        self.assertEqual((mov.motivo, mov.cantidad, mov.usuario), (Mov.INICIAL, 4, self.admin))

    def test_precio_vacio_es_a_consultar(self):
        self.client.post(reverse("gestion:producto_nuevo"), datos_producto(self.cat, precio_venta="", stock_inicial=0))
        p = Producto.objects.get(referencia="KIT-6T40")
        self.assertIsNone(p.precio_base)
        self.assertFalse(p.se_vende_en_linea)

    def test_editar_no_pisa_el_stock_vendido_mientras_tanto(self):
        url = self.url("producto_editar")
        self.client.get(url)  # la administradora abre el formulario con 5 unidades
        inventario.mover(self.producto.pk, -1, Mov.VENTA)  # entretanto se vende una
        datos = datos_producto(self.cat, nombre="Filtro 6T40 nuevo", referencia="", precio_venta="120.000")
        datos.pop("stock_inicial")
        self.client.post(url, datos)
        self.producto.refresh_from_db()
        self.assertEqual((self.producto.nombre, self.producto.precio, self.producto.stock), ("Filtro 6T40 nuevo", 120000, 4))

    def test_referencia_repetida(self):
        self.producto.referencia = "KIT-6T40"
        self.producto.save()
        r = self.client.post(reverse("gestion:producto_nuevo"), datos_producto(self.cat))
        self.assertContains(r, "Ya hay otro producto con esa referencia")

    def test_anios_al_reves(self):
        r = self.client.post(reverse("gestion:producto_nuevo"), datos_producto(self.cat, **{
            "compat-0-marca": "Kia", "compat-0-anio_desde": 2018, "compat-0-anio_hasta": 2010,
        }))
        self.assertContains(r, "Debe ser igual o posterior")
        self.assertFalse(Producto.objects.filter(referencia="KIT-6T40").exists())

    def test_fotos_valida_y_demasiado_grande(self):
        datos = datos_producto(self.cat, imagen=png(), **{"fotos-0-imagen": png("2.png"), "fotos-0-orden": 1})
        self.client.post(reverse("gestion:producto_nuevo"), datos)
        p = Producto.objects.get(referencia="KIT-6T40")
        self.assertTrue(p.imagen)
        self.assertEqual(p.fotos.count(), 1)

        grande = png("grande.png")
        grande.size = 6 * 1024 * 1024
        from gestion.forms_productos import validar_foto
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            validar_foto(grande)

    def test_ocultar_saca_el_producto_de_la_tienda_y_del_carrito(self):
        comprador = self.client_class()  # el personal no compra: el carrito es de un cliente
        comprador.force_login(Usuario.objects.create_user(email="compra@example.com", password="x", first_name="C"))
        comprador.post(reverse("tienda:agregar", args=[self.producto.pk]))
        self.client.post(self.url("producto_activo"))
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.activo)
        self.assertEqual(self.client.get(self.producto.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("tienda:catalogo")), "Filtro 6T40")
        self.assertEqual(comprador.get(reverse("tienda:carrito")).context["lineas"], [])
        self.client.post(self.url("producto_activo"))
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.activo)


class InventarioTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def ajustar(self, tipo, cantidad, nota=""):
        return self.client.post(self.url("producto_stock"), {"tipo": tipo, "cantidad": cantidad, "nota": nota})

    def test_entrada_y_salida_quedan_en_el_historial(self):
        self.ajustar("entrada", 10, "Llegó pedido del proveedor")
        self.ajustar("salida", 3, "Conteo físico")
        self.assertEqual(self.stock(), 12)
        movs = list(self.producto.movimientos.order_by("pk").values_list("motivo", "cantidad", "stock_resultante", "nota"))
        self.assertEqual(movs, [("entrada", 10, 15, "Llegó pedido del proveedor"), ("salida", -3, 12, "Conteo físico")])
        r = self.client.get(self.url("producto"))
        self.assertContains(r, "Llegó pedido del proveedor")

    def test_no_deja_el_stock_negativo(self):
        r = self.ajustar("salida", 6)
        self.assertEqual(self.stock(), 5)
        self.assertFalse(self.producto.movimientos.exists())
        self.assertContains(self.client.get(self.url("producto")), "Solo hay 5 unidades")

    def test_ventas_y_cancelaciones_quedan_en_el_historial(self):
        req = RequestFactory().get("/")
        req.session = self.client.session
        carrito = Carrito(req)
        carrito.agregar(self.producto, 2)
        pedido = crear_pedido(self.cliente, carrito)
        cancelar_pedido(pedido, vencido=True)
        movs = list(self.producto.movimientos.order_by("pk").values_list("motivo", "cantidad", "stock_resultante", "pedido"))
        self.assertEqual(movs, [("venta", -2, 3, pedido.pk), ("cancelacion", 2, 5, pedido.pk)])
        self.assertEqual(self.stock(), 5)


class ListaTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        Compatibilidad.objects.create(producto=self.producto, marca="Chevrolet", modelo="Cruze", caja="6T40")
        self.bajo = Producto.objects.create(categoria=self.cat, nombre="Solenoide", precio_base=1000, stock=1)
        self.consultar = Producto.objects.create(categoria=self.cat, nombre="Módulo TCM", stock=0)

    def nombres(self, **filtros):
        r = self.client.get(reverse("gestion:productos"), filtros)
        return {p.nombre for p in r.context["pagina"].object_list}

    def test_filtros(self):
        self.assertEqual(self.nombres(estado="stock_bajo"), {"Solenoide"})
        self.assertEqual(self.nombres(estado="consultar"), {"Módulo TCM"})
        self.assertEqual(self.nombres(q="cruze"), {"Filtro 6T40"})

    def test_la_tienda_encuentra_por_vehiculo_compatible(self):
        r = self.client.get(reverse("tienda:catalogo"), {"q": "cruze"})
        self.assertContains(r, "Filtro 6T40")
        r = self.client.get(self.producto.get_absolute_url())
        self.assertContains(r, "Vehículos compatibles")


class CategoriasTests(Base):
    def test_crear_editar_y_ocultar(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("gestion:categorias"), {"nombre": "Solenoides", "descripcion": "", "orden": 3, "activa": "on"})
        self.assertTrue(Categoria.objects.filter(nombre="Solenoides").exists())
        self.client.post(reverse("gestion:categoria_editar", args=[self.cat.pk]), {"nombre": "Kits", "orden": 1})
        self.cat.refresh_from_db()
        self.assertFalse(self.cat.activa)
        self.assertNotContains(self.client.get(reverse("tienda:catalogo")), "Filtro 6T40")


class PermisosProductosTests(Base):
    def test_supervisor_ve_pero_no_cambia_nada(self):
        self.client.force_login(self.supervisor)
        self.assertEqual(self.client.get(reverse("gestion:productos")).status_code, 200)
        r = self.client.get(self.url("producto"))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Ajustar stock")
        self.assertNotContains(r, self.url("producto_editar"))
        self.assertEqual(self.client.get(reverse("gestion:categorias")).status_code, 200)
        codigos = [
            self.client.get(reverse("gestion:producto_nuevo")).status_code,
            self.client.post(reverse("gestion:producto_nuevo"), datos_producto(self.cat)).status_code,
            self.client.get(self.url("producto_editar")).status_code,
            self.client.post(self.url("producto_activo")).status_code,
            self.client.post(self.url("producto_stock"), {"tipo": "entrada", "cantidad": 9}).status_code,
            self.client.post(reverse("gestion:categorias"), {"nombre": "Nueva", "orden": 1}).status_code,
            self.client.get(reverse("gestion:categoria_editar", args=[self.cat.pk])).status_code,
        ]
        self.assertEqual(codigos, [403] * 7)
        self.producto.refresh_from_db()
        self.assertEqual((self.producto.stock, self.producto.activo), (5, True))
        self.assertEqual(Producto.objects.count(), 1)
        self.assertEqual(Categoria.objects.count(), 1)

    def test_cliente_recibe_403(self):
        self.client.force_login(self.cliente)
        for url in (reverse("gestion:productos"), self.url("producto"), reverse("gestion:categorias")):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_administradora_no_borra_productos(self):
        self.assertFalse(self.admin.has_perm("tienda.delete_producto"))
        self.client.force_login(self.admin)
        r = self.client.post(reverse("admin:tienda_producto_delete", args=[self.producto.pk]), {"post": "yes"})
        self.assertEqual(r.status_code, 403)
