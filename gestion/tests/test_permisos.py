"""Roles y permisos del panel: python manage.py test gestion"""
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse

from gestion.roles import ADMINISTRADORA, PERMISOS, SUPERVISOR, asignar_rol, rol_de, sincronizar_roles
from tienda.models import Categoria, Pedido, Producto

Usuario = get_user_model()

PANTALLAS = {
    "resumen": "gestion:inicio",
    "citas": "gestion:citas",
    "productos": "gestion:productos",
    "pedidos": "gestion:pedidos",
    "usuarios": "gestion:usuarios",
}


def crear(email, rol=None, **extra):
    u = Usuario.objects.create_user(email=email, password="Clave-Segura-2026", first_name="X", **extra)
    if rol:
        asignar_rol(u, rol)
    return u


class RolesTests(TestCase):
    def test_los_grupos_existen_con_sus_permisos(self):
        for nombre, codigos in PERMISOS.items():
            grupo = Group.objects.get(name=nombre)
            self.assertEqual(grupo.permissions.count(), len(codigos))

    def test_supervisor_solo_tiene_permisos_de_ver(self):
        sup = crear("papa@example.com", "supervisor")
        self.assertTrue(sup.has_perm("tienda.view_pedido"))
        for perm in ("tienda.change_pedido", "tienda.add_producto", "tienda.change_producto",
                     "citas.change_cita", "gestion.generar_comprobante", "tienda.delete_pedido"):
            self.assertFalse(sup.has_perm(perm), perm)
        self.assertTrue(sup.has_perm("gestion.ver_comprobante"))
        grupo = Group.objects.get(name=SUPERVISOR)
        prohibidos = grupo.permissions.exclude(codename__startswith="view_").exclude(
            codename__in=["acceder", "ver_ventas", "ver_comprobante"]
        )
        self.assertFalse(prohibidos.exists())

    def test_administradora_maneja_todo_menos_usuarios_y_no_borra(self):
        adm = crear("hermana@example.com", "administradora")
        for perm in ("tienda.change_pedido", "tienda.add_producto", "tienda.change_producto",
                     "citas.change_cita", "gestion.generar_comprobante", "gestion.ver_ventas"):
            self.assertTrue(adm.has_perm(perm), perm)
        for perm in ("gestion.gestionar_usuarios", "cuentas.change_usuario", "tienda.delete_producto",
                     "tienda.delete_pedido"):
            self.assertFalse(adm.has_perm(perm), perm)

    def test_sincronizar_corrige_cambios_hechos_a_mano(self):
        from django.contrib.auth.models import Permission

        grupo = Group.objects.get(name=SUPERVISOR)
        grupo.permissions.add(Permission.objects.get(codename="change_pedido"))
        sincronizar_roles()
        self.assertFalse(grupo.permissions.filter(codename="change_pedido").exists())

    def test_quitar_rol_lo_vuelve_cliente(self):
        u = crear("ex@example.com", "administradora")
        self.assertTrue(u.is_staff)
        asignar_rol(u, "ninguno")
        u = Usuario.objects.get(pk=u.pk)
        self.assertFalse(u.is_staff)
        self.assertEqual(u.groups.count(), 0)
        self.assertFalse(u.has_perm("tienda.view_pedido"))

    def test_rol_para_mostrar(self):
        self.assertEqual(rol_de(Usuario.objects.create_superuser(email="eimy@example.com", password="x")), "Superadmin")
        self.assertEqual(rol_de(crear("a@example.com", "administradora")), ADMINISTRADORA)
        self.assertEqual(rol_de(crear("c@example.com")), "")

    def test_comando_asignar_rol(self):
        crear("nuevo@example.com")
        salida = StringIO()
        call_command("asignar_rol", "NUEVO@example.com", "supervisor", stdout=salida)
        self.assertIn("Supervisor", salida.getvalue())
        self.assertTrue(Usuario.objects.get(email="nuevo@example.com").groups.filter(name=SUPERVISOR).exists())
        with self.assertRaises(CommandError):
            call_command("asignar_rol", "noexiste@example.com", "supervisor")


class AccesoTests(TestCase):
    def setUp(self):
        self.superadmin = Usuario.objects.create_superuser(email="eimy@example.com", password="x")
        self.admin = crear("hermana@example.com", "administradora")
        self.supervisor = crear("papa@example.com", "supervisor")
        self.cliente = crear("cliente@example.com")
        self.staff_sin_rol = crear("staff@example.com", is_staff=True)

    def estado(self, usuario, pantalla):
        if usuario:
            self.client.force_login(usuario)
        else:
            self.client.logout()
        return self.client.get(reverse(PANTALLAS[pantalla])).status_code

    def test_sin_sesion_va_a_ingresar(self):
        for pantalla in PANTALLAS:
            self.assertEqual(self.estado(None, pantalla), 302, pantalla)

    def test_clientes_reciben_403_en_todas_las_pantallas_del_personal(self):
        for pantalla in PANTALLAS:
            self.assertEqual(self.estado(self.cliente, pantalla), 403, pantalla)
        self.assertContains(self.client.get(reverse("gestion:inicio")), "No tienes permiso", status_code=403)

    def test_personal_sin_rol_recibe_403(self):
        for pantalla in PANTALLAS:
            self.assertEqual(self.estado(self.staff_sin_rol, pantalla), 403, pantalla)

    def test_cada_rol_entra_solo_a_lo_suyo(self):
        esperado = {
            "superadmin": {p: 200 for p in PANTALLAS},
            "admin": {**{p: 200 for p in PANTALLAS}, "usuarios": 403},
            "supervisor": {**{p: 200 for p in PANTALLAS}, "usuarios": 403},
        }
        for nombre, usuario in (("superadmin", self.superadmin), ("admin", self.admin), ("supervisor", self.supervisor)):
            for pantalla, codigo in esperado[nombre].items():
                self.assertEqual(self.estado(usuario, pantalla), codigo, f"{nombre} → {pantalla}")

    def test_el_menu_muestra_solo_lo_que_le_corresponde(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("gestion:inicio"))
        titulos = [i["titulo"] for i in r.context["menu_gestion"]]
        self.assertEqual(titulos, ["Resumen", "Citas", "Productos", "Pedidos y ventas"])
        self.assertNotContains(r, reverse("gestion:usuarios"))

        self.client.force_login(self.superadmin)
        r = self.client.get(reverse("gestion:inicio"))
        self.assertIn("Usuarios", [i["titulo"] for i in r.context["menu_gestion"]])

    def test_supervisor_ve_aviso_de_solo_lectura_y_sin_botones_de_editar(self):
        self.client.force_login(self.supervisor)
        r = self.client.get(reverse("gestion:citas"))
        self.assertContains(r, "Solo lectura")
        self.assertNotContains(r, "Nueva cita")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("gestion:citas"))
        self.assertNotContains(r, "Solo lectura")
        self.assertContains(r, "Nueva cita")

    def test_enlace_gestion_en_el_menu_del_sitio(self):
        self.client.force_login(self.cliente)
        self.assertNotContains(self.client.get(reverse("tienda:catalogo")), reverse("gestion:inicio"))
        self.client.force_login(self.supervisor)
        self.assertContains(self.client.get(reverse("tienda:catalogo")), reverse("gestion:inicio"))


class SupervisorNoGuardaTests(TestCase):
    """«Solo ver» se cumple en el servidor: el supervisor no puede guardar aunque envíe el formulario."""

    def setUp(self):
        self.supervisor = crear("papa@example.com", "supervisor")
        cat = Categoria.objects.create(nombre="Filtros")
        self.producto = Producto.objects.create(categoria=cat, nombre="Filtro", precio_base=1000, stock=5)
        cliente = crear("cliente@example.com")
        self.pedido = Pedido.objects.create(cliente=cliente, total=1000)
        self.client.force_login(self.supervisor)

    def test_no_edita_productos_en_el_admin(self):
        url = reverse("admin:tienda_producto_change", args=[self.producto.pk])
        self.assertEqual(self.client.get(url).status_code, 200)  # puede verlo
        r = self.client.post(url, {"nombre": "Cambiado", "stock": 0})
        self.assertEqual(r.status_code, 403)
        self.producto.refresh_from_db()
        self.assertEqual((self.producto.nombre, self.producto.stock), ("Filtro", 5))

    def test_no_borra_ni_ejecuta_acciones_sobre_pedidos(self):
        url = reverse("admin:tienda_pedido_changelist")
        r = self.client.post(url, {"action": "accion_confirmar_pago", "_selected_action": [self.pedido.pk]})
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.PENDIENTE)
        r = self.client.post(reverse("admin:tienda_pedido_delete", args=[self.pedido.pk]), {"post": "yes"})
        self.assertEqual(r.status_code, 403)
        self.assertTrue(Pedido.objects.filter(pk=self.pedido.pk).exists())

    def test_no_entra_a_usuarios(self):
        self.assertEqual(self.client.get(reverse("admin:cuentas_usuario_changelist")).status_code, 403)
