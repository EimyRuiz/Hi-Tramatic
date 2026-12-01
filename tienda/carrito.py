"""Carrito guardado en la sesión: {"id_producto": cantidad}. Funciona sin cuenta."""
from .models import Producto

CLAVE = "carrito"
MAX_POR_PRODUCTO = 20


class Carrito:
    def __init__(self, request):
        self.session = request.session
        self.datos = {k: int(v) for k, v in self.session.get(CLAVE, {}).items()}

    def _guardar(self):
        self.session[CLAVE] = self.datos
        self.session.modified = True

    def cantidad_de(self, producto):
        return self.datos.get(str(producto.pk), 0)

    def poner(self, producto, cantidad):
        """Deja `cantidad` unidades (0 = quitar), sin pasar del stock. Devuelve lo que quedó."""
        tope = min(producto.stock, MAX_POR_PRODUCTO) if producto.se_vende_en_linea else 0
        cantidad = max(0, min(int(cantidad), tope))
        if cantidad:
            self.datos[str(producto.pk)] = cantidad
        else:
            self.datos.pop(str(producto.pk), None)
        self._guardar()
        return cantidad

    def agregar(self, producto, cantidad=1):
        return self.poner(producto, self.cantidad_de(producto) + int(cantidad))

    def vaciar(self):
        self.datos = {}
        self._guardar()

    def lineas(self):
        """Productos del carrito con su subtotal. Quita los que ya no se venden."""
        productos = Producto.objects.visibles().select_related("categoria").in_bulk(
            [int(k) for k in self.datos]
        )
        lineas, cambio = [], False
        for clave, cantidad in list(self.datos.items()):
            producto = productos.get(int(clave))
            if producto is None or not producto.se_vende_en_linea:
                self.datos.pop(clave)
                cambio = True
                continue
            if cantidad > producto.stock:
                cantidad = self.datos[clave] = producto.stock
                cambio = True
            lineas.append(
                {"producto": producto, "cantidad": cantidad, "subtotal": producto.precio * cantidad}
            )
        if cambio:
            self._guardar()
        return lineas

    @property
    def unidades(self):
        return sum(self.datos.values())

    def __len__(self):
        return len(self.datos)
