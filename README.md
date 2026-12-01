# HI-TRAMATIC · Sitio web, Fase 1

Sitio público, agendamiento de citas, cuentas de clientes y calendario de gestión.
Hecho con **Django + PostgreSQL** (SQLite mientras desarrollas).

## Qué incluye la Fase 1

- **Sitio público:** inicio con animaciones, servicios, nosotros, contacto con mapa y política de datos.
- **Cuentas:** registro con aceptación de tratamiento de datos, ingreso con correo, recuperar contraseña, perfil, vehículos y citas del cliente.
- **Citas:** agendar, reprogramar y cancelar. Reglas en `config/settings.py` → `CITAS`:
  - Una sola cita por franja: una hora que ya tomó un cliente no la puede volver a tomar él ni otro cliente (`CAPACIDAD = 1`, y la base de datos lo garantiza con una restricción única)
  - Un vehículo solo puede tener una cita activa por día (al agendar, reprogramar o posponer); con otro carro o en otro día sí se puede
  - franjas de 30 minutos, lunes a viernes 7:00–18:00 y sábados 7:00–13:00
  - se agenda desde mañana y hasta 60 días adelante
  - el cliente cancela o reprograma hasta 6 horas antes
  - se confirman solas; el correo de confirmación sale al instante
- **Gestión (personal del taller):**
  - panel propio en `/gestion/` (ver «Panel de gestión y roles»)
  - **citas** en `/gestion/citas/`: calendario mensual con el detalle del día. Cada cita muestra el cliente (con enlaces para llamar y por WhatsApp), el vehículo, la falla y las citas anteriores de ese vehículo. Se puede posponer, confirmar, marcar como completada o cancelar. La dirección vieja `/citas/gestion/calendario/` redirige aquí.
  - al **posponer**, el personal puede elegir hoy o cualquier fecha futura, respetando horario, días cerrados y cupo. La cita queda «pospuesta» y el cliente recibe un correo con la nueva fecha y el mensaje del taller. Cuando el cliente acepta, se **confirma**. Al **cancelar** también se le avisa por correo, con el motivo.
  - estas reglas están en `citas/services.py` y las usan tanto el panel como el admin de Django
  - panel de Django en `/admin/` para clientes, vehículos y días no laborables

## Tienda (Fase 2)

En `/tienda/`: kits de reparación, filtros, cuerpos de válvulas, módulos TCM, solenoides, aceites ATF, convertidores y repuestos varios.

- **Catálogo:** categorías, búsqueda por nombre, referencia, caja o vehículo (ej.: "6T40", "Cruze"), ficha de producto con compatibilidad y disponibilidad.
- **Precio a consultar:** si un producto no tiene precio (típico en módulos), no se vende en línea y muestra un botón para cotizar por WhatsApp.
- **Precios:** el personal escribe el **precio de venta con IVA incluido** y se guarda como **base sin IVA + IVA** (19 %, 5 % o exento). La base es el precio dividido entre (1 + %) y el IVA es la diferencia, así que base + IVA siempre da exactamente el precio de venta (calculando el IVA como % de la base, cerca del 16 % de los precios redondos no cuadrarían en pesos enteros). Cada pedido guarda su subtotal, su IVA y su total.
- **Carrito:** funciona sin cuenta; para comprar sí se necesita una. Permite agregar, quitar y cambiar cantidades, y no deja pedir más unidades de las que hay. Tiene solo dos botones:
  - **Pagar:** crea el pedido en «Pendiente de pago», reserva el stock y muestra la pantalla de pago (datos de transferencia, datos de entrega y el botón «Ya pagué»). Vence a los `PEDIDO_MINUTOS_PAGO` minutos (20).
  - **Comprar por WhatsApp:** crea el mismo pedido, reserva el stock y abre WhatsApp con el número del pedido, los productos y el total. Vence a las `PEDIDO_HORAS_WHATSAPP` horas (24).
- **Vencimiento:** si no se paga a tiempo, el pedido se cancela, el stock vuelve y los productos regresan al carrito del cliente. Para comprar tiene que pulsar «Pagar» otra vez, lo que crea un pedido nuevo. **«Ya pagué»** detiene el vencimiento hasta que el personal confirme o rechace el pago (si lo rechaza, empieza a correr un plazo nuevo). Un pedido pagado nunca vence.
- **Estados:** pendiente de pago → pagado → en preparación → listo para recoger / enviado (con transportadora, TCC por defecto, y número de guía) → entregado. También cancelado. Todo cambio de estado pasa por `tienda/services.py`; la confirmación de pago es una sola función (`confirmar_pago`) para que la use una pasarela más adelante.
- **Mis pedidos:** lista enumerada («Pedido #12») con estado y un botón de WhatsApp en cada pedido. También hay un botón general, «Preguntar por el estado de mi pedido»: si el cliente tiene un solo pedido va directo; si tiene varios, primero elige uno. El detalle del pedido muestra el avance, la guía, y la base, el IVA y el total.
- **Productos en el panel** (`/gestion/productos/`): lista con búsqueda y filtros (categoría, visibles u ocultos, stock bajo, precio a consultar). Permite crear, editar y ocultar o volver a mostrar productos. Cada producto tiene referencia, marca, descripción, precio, foto principal y hasta 6 fotos más (JPG, PNG o WEBP de máximo 5 MB), y una tabla de **vehículos compatibles** (marca, modelo, años y caja). La búsqueda de la tienda también encuentra productos por esos vehículos. Las categorías se crean, editan y ocultan en `/gestion/categorias/`. Productos y categorías no se borran, para no romper pedidos ni el historial.
- **Inventario:** el stock solo cambia por cuatro caminos: el stock inicial al crear el producto, las ventas (se reserva al hacer el pedido), las cancelaciones (vuelve) y **«Ajustar stock»** (entrada o salida de unidades, con una nota). Todo queda en el historial de la ficha del producto, con fecha, quién lo hizo y el pedido relacionado. El formulario de edición no cambia el stock, para no pisar una venta que ocurra mientras está abierto. La alerta de stock bajo de cada producto se muestra en el Resumen y en la lista.
- **Pedidos en el panel** (`/gestion/pedidos/`): lista con búsqueda (número, cliente, celular o guía) y filtros por estado (incluido «pago en revisión»), por canal (web o WhatsApp) y por fechas, con el total filtrado sin contar los cancelados. En el detalle de cada pedido se puede **confirmar o rechazar el pago**, pasar al siguiente estado (para «Enviado» se exige la guía; la transportadora es TCC por defecto), guardar la guía o una nota sin cambiar el estado, y cancelar con un motivo. Cada cambio de estado avisa al cliente por correo.
- **Ventas** (`/gestion/ventas/`): total, base, IVA, número de pedidos y venta promedio de hoy, esta semana, este mes, el mes anterior, el año o unas fechas a elegir. Muestra el desglose por canal, los productos más vendidos y una tabla por día. Cuenta los pedidos con pago confirmado en el período que no se cancelaron.
- **Comprobante de venta en PDF** (`tienda/comprobante.py`, con reportlab): logo, datos del taller y del cliente, número y fechas del pedido, ítems con base, IVA y total, y un enlace «Preguntar por mi pedido por WhatsApp». **Solo existe para pedidos pagados** y aclara que no reemplaza la factura electrónica. El cliente lo descarga desde el detalle de su pedido; la Administradora y el Superadmin, desde el panel; el Supervisor solo puede verlo en el navegador.

Para ver la tienda con productos mientras subes los reales:

```bash
python manage.py cargar_tienda_ejemplo           # 8 categorías y 41 productos de ejemplo
python manage.py cargar_tienda_ejemplo --borrar  # quita los productos de ejemplo
```

Los productos de ejemplo tienen referencias `EJ-...` y **precios inventados**. Bórralos o corrígelos antes de publicar.

## Panel de gestión y roles

El personal entra a `/gestion/`, un panel con el diseño del sitio. Su menú muestra solo las secciones que le permite su rol:

| Rol | Qué puede hacer |
|---|---|
| **Superadmin** | Todo, incluidos usuarios y roles. Es un superusuario (`createsuperuser`). |
| **Administradora** | Citas, productos, pedidos y ventas, y generar comprobantes. No ve usuarios y no borra productos ni pedidos. |
| **Supervisor** | Ve citas, productos, pedidos, ventas y comprobantes. No crea, no edita y no borra nada. |

- Un cliente, o alguien del personal sin rol, recibe **403** en todas las pantallas del personal.
- Al ingresar, el personal va directo a `/gestion/`. El panel no lleva el menú ni el pie del sitio; para ver el sitio está el botón **Volver a la tienda**.
- El personal no agenda citas, no usa el carrito, no compra y no tiene *Mi cuenta*: esas pantallas lo devuelven a su panel, y en el sitio no le aparecen esos botones. Para probarlas hay que usar una cuenta de cliente.
- Los permisos se revisan en el servidor (`gestion/permisos.py` → `requiere_permiso`). Ocultar botones es solo una ayuda visual.
- Los roles son grupos de Django. Sus permisos están en `gestion/roles.py` y se vuelven a dejar así después de cada `migrate`, aunque alguien los cambie a mano en el admin.

### Usuarios (solo Superadmin)

En `/gestion/usuarios/` están todas las cuentas, con búsqueda por nombre, correo o celular y pestañas para Clientes, Personal y Desactivados. La ficha de cada cuenta muestra sus datos, vehículos, pedidos, citas y lo que ha pagado. Desde ahí:

- **Asignar rol:** Administradora, Supervisor o Cliente (sin acceso al panel). El cambio aplica de inmediato.
- **Desactivar o reactivar la cuenta:** una cuenta desactivada no puede ingresar, y si tenía la sesión abierta se le cierra. Sus pedidos y citas se conservan.
- Nadie puede cambiarse el rol ni desactivarse a sí mismo, y a otra cuenta Superadmin no se le toca desde el panel. Eso se hace con `createsuperuser` o en el admin de Django.

Para dar un rol, la persona primero se registra en el sitio. También se puede hacer desde la terminal:

```bash
python manage.py asignar_rol correo@ejemplo.com administradora
python manage.py asignar_rol correo@ejemplo.com supervisor
python manage.py asignar_rol correo@ejemplo.com ninguno   # vuelve a ser cliente
```

## Puesta en marcha en tu computador

Requiere Python 3.11 o superior.

```powershell
# Windows (PowerShell)
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

```bash
# Linux / macOS
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` incluye `argon2-cffi`, que cifra las contraseñas: así ingresar y registrarse es casi inmediato. Si no está instalado, el sitio usa scrypt, que es seguro pero tarda alrededor de un segundo en equipos lentos.

Luego, **en este orden** (importante porque el usuario es personalizado):

```bash
python manage.py makemigrations cuentas citas
python manage.py migrate
python manage.py createsuperuser
npm run dev
```

Abre http://127.0.0.1:8000/. En desarrollo los correos se imprimen en la terminal.

Pruebas:

```bash
python manage.py test                                   # todas (requiere Django)
python -m pytest citas/tests/test_disponibilidad.py     # solo las reglas de citas
```

`npm run dev` desde la carpeta raíz es lo mismo que `python manage.py runserver` (usa el Python del `venv`). `npm test` corre las pruebas.

## Fotos del sitio

Las fotos van en `static/img/fotos/` con estos nombres. Mientras una no exista, el sitio muestra un recuadro marcado que dice qué foto va ahí; al copiar el archivo aparece sola (en producción, corre `collectstatic` después).

| Archivo | Dónde sale | Qué foto |
|---|---|---|
| `portada.jpg` | Portada del inicio | Caja automática sobre el banco, taller detrás (1800 × 1200) |
| `video-miniatura.jpg` | Tarjeta «Conoce nuestro trabajo» | Cuadro del video del taller |
| `servicio-cajas.jpg`, `servicio-mantenimiento.jpg`, `servicio-diagnostico.jpg`, `servicio-modulos.jpg` | Inicio y Servicios | Una por servicio (1200 × 900) |
| `scanner.jpg` | Inicio, «Tecnología» | Scanner conectado al vehículo |
| `familia.jpg`, `tecnico.jpg`, `fachada.jpg`, `equipos.jpg` | Nosotros | La familia, el técnico trabajando, la fachada y los equipos |

Las reseñas de Google del inicio se escriben en `config/settings.py` → `TALLER["testimonios"]` (texto y nombre). Si la lista está vacía, se muestra el puntaje con un enlace a Google.

## Cosas que debes ajustar

| Qué | Dónde |
|---|---|
| Teléfono, horario, redes, equipos, reseñas | `config/settings.py` → `TALLER` |
| Enlace de Facebook (está vacío) | `TALLER["redes"]` → `url` |
| Reglas de citas | `config/settings.py` → `CITAS` |
| **Datos bancarios para transferencias** (están "por definir") | `config/settings.py` → `TIENDA` |
| **NIT del taller** (sale en el comprobante; está "por definir") | `config/settings.py` → `TALLER["nit"]` |
| Productos, precios, fotos y stock | Admin → Tienda → Productos |
| Textos de servicios y proceso | `core/contenido.py` |
| Historia en "Nosotros" | `templates/core/nosotros.html` |
| Festivos y días sin atención | Admin → Días no laborables |

Los festivos no vienen cargados: agrégalos en el admin para que no se ofrezcan citas esos días.

## Pedidos vencidos

El comando `cancelar_pedidos_vencidos` cancela los pedidos sin pagar que ya vencieron y libera su stock. Prográmalo **cada minuto** con cron en el servidor:

```
* * * * *  cd /ruta/al/proyecto && venv/bin/python manage.py cancelar_pedidos_vencidos
```

Aunque el cron no corra, cuando un cliente abre la tienda o su cuenta se cancelan sus pedidos vencidos, así que nunca ve uno vencido como vigente.

## Recordatorios por correo

El comando `enviar_recordatorios` avisa a quienes tienen cita al día siguiente. Programa su ejecución una vez al día (por ejemplo, a las 5 p. m.) con cron en el servidor:

```
0 17 * * *  cd /ruta/al/proyecto && venv/bin/python manage.py enviar_recordatorios
```

Los recordatorios por WhatsApp quedan para la Fase 3 (requieren la API oficial de WhatsApp Business).

## Producción (VPS)

1. PostgreSQL: crea la base y el usuario; define `DB_*` en el entorno.
2. Copia `.env.example` a `.env` y completa los valores (`DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, hosts y correo).
3. `python manage.py collectstatic` y `python manage.py migrate`.
4. Corre `gunicorn config.wsgi` detrás de Nginx con HTTPS, y haz que Nginx envíe `X-Forwarded-Proto`.
5. Cambia `DJANGO_ADMIN_URL` para que el panel no esté en `/admin/`.

## Limitaciones conocidas

- Si dos clientes reservan la última franja en el mismo instante, ambos podrían quedar dentro del cupo. Con el volumen del taller es improbable, y el calendario permite corregirlo.
- Las citas exigen cuenta (así el cliente las ve en su panel y recibe correos).
- La tienda no cobra en línea ni emite factura electrónica: la pasarela de pago y la facturación quedan para después. Mientras tanto, el personal confirma a mano el pago por transferencia.
- El valor del envío a domicilio no se calcula en la web: se acuerda con el cliente por WhatsApp.
- El texto de `templates/core/privacidad.html` es un borrador: que lo revise el contador o un abogado antes de publicar.
