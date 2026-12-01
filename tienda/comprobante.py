"""Comprobante de venta en PDF (reportlab). No es una factura electrónica.

Solo se genera para pedidos pagados (Pedido.esta_pagado). Quién puede descargarlo
lo deciden las vistas: el dueño del pedido y el personal con permiso.
"""
from io import BytesIO

from django.conf import settings
from django.http import Http404, HttpResponse
from django.contrib.staticfiles import finders
from django.utils import timezone
from django.utils.html import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import whatsapp
from .templatetags.tienda_extras import pesos

ROJO = colors.HexColor("#9b0426")
NEGRO = colors.HexColor("#0c0c0d")
GRIS = colors.HexColor("#5c5c63")
LINEA = colors.HexColor("#e4e4e7")
FONDO = colors.HexColor("#f6f6f7")

TEXTO = ParagraphStyle("texto", fontName="Helvetica", fontSize=9, leading=12.5, textColor=NEGRO)
PEQUENO = ParagraphStyle("pequeno", parent=TEXTO, fontSize=8, leading=11, textColor=GRIS)
ETIQUETA = ParagraphStyle("etiqueta", parent=TEXTO, fontName="Helvetica-Bold", fontSize=7.5, textColor=ROJO, leading=10)
TITULO = ParagraphStyle("titulo", parent=TEXTO, fontName="Helvetica-Bold", fontSize=14, leading=17, alignment=TA_RIGHT)
DERECHA = ParagraphStyle("derecha", parent=TEXTO, alignment=TA_RIGHT)
MARCA = ParagraphStyle("marca", parent=TEXTO, fontName="Helvetica-Bold", fontSize=15, leading=18)


class NoPagado(Exception):
    """El comprobante solo existe para pedidos pagados."""


def nombre_archivo(pedido):
    return f"comprobante-venta-HI-TRAMATIC-pedido-{pedido.pk}.pdf"


def _p(texto, estilo=TEXTO):
    return Paragraph(texto, estilo)


def _fecha(valor):
    return timezone.localtime(valor).strftime("%d/%m/%Y %I:%M %p").replace("AM", "a. m.").replace("PM", "p. m.")


def generar(pedido):
    """Devuelve los bytes del PDF."""
    if not pedido.esta_pagado:
        raise NoPagado("El pedido no está pagado.")

    t = settings.TALLER
    cliente = pedido.cliente
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=LETTER, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Comprobante de venta · Pedido {pedido.codigo}", author=t["razon_social"],
        subject="Comprobante de venta", creator="HI-TRAMATIC",
    )
    ancho = doc.width
    partes = []

    # Encabezado: logo y datos del taller | título y número
    logo_ruta = finders.find("img/logo.png")
    logo = Image(logo_ruta, width=30 * mm, height=30 * mm * 1078 / 1399) if logo_ruta else _p("HI-TRAMATIC", MARCA)
    taller = [
        _p(f"<b>{escape(t['razon_social'])}</b>", TEXTO),
        _p(f"NIT {escape(t.get('nit', ''))}", PEQUENO),
        _p(f"{escape(t['direccion'])}, {escape(t['ciudad'])}", PEQUENO),
        _p(f"WhatsApp {escape(t['telefono_visible'])} · {escape(t['correo'])}", PEQUENO),
    ]
    titulo = [
        _p("COMPROBANTE DE VENTA", TITULO),
        Spacer(1, 2 * mm),
        _p(f"<b>Pedido {pedido.codigo}</b>", DERECHA),
        _p(f"Fecha del pedido: {_fecha(pedido.creado)}", DERECHA),
        _p(f"Pago confirmado: {_fecha(pedido.pagado_en)}", DERECHA),
    ]
    cab = Table([[logo, taller, titulo]], colWidths=[34 * mm, ancho * 0.36, ancho - 34 * mm - ancho * 0.36])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    partes += [cab, Spacer(1, 4 * mm)]

    # Línea roja
    linea = Table([[""]], colWidths=[ancho], rowHeights=[1.2 * mm])
    linea.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ROJO)]))
    partes += [linea, Spacer(1, 5 * mm)]

    # Cliente | entrega y pago
    if pedido.entrega == pedido.Entrega.DOMICILIO:
        entrega = f"Envío a domicilio: {escape(pedido.direccion)}, {escape(pedido.ciudad)}"
    else:
        entrega = f"Recoger en el taller: {escape(t['direccion'])}"
    if pedido.guia:
        entrega += f"<br/>Guía: {escape(pedido.transportadora)} {escape(pedido.guia)}"
    datos = Table(
        [
            [_p("CLIENTE", ETIQUETA), _p("ENTREGA Y PAGO", ETIQUETA)],
            [
                _p(f"<b>{escape(cliente.nombre_completo)}</b><br/>{escape(cliente.email)}"
                   f"<br/>Celular: {escape(pedido.telefono or cliente.telefono or '—')}"),
                _p(f"{entrega}<br/>Forma de pago: {escape(pedido.get_metodo_pago_display())}"
                   f"<br/>Pedido por: {escape(pedido.get_canal_display())}"),
            ],
        ],
        colWidths=[ancho / 2, ancho / 2],
    )
    datos.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
    ]))
    partes += [datos, Spacer(1, 6 * mm)]

    # Ítems
    filas = [[_p("<b>Cant.</b>"), _p("<b>Descripción</b>"), _p("<b>Base</b>", DERECHA),
              _p("<b>IVA</b>", DERECHA), _p("<b>Total</b>", DERECHA)]]
    for i in pedido.items.all():
        ref = f'<br/><font size="7.5" color="#5c5c63">Ref. {escape(i.referencia)}</font>' if i.referencia else ""
        unitario = (
            f'<br/><font size="7.5" color="#5c5c63">{i.cantidad} x {pesos(i.precio_unitario)}</font>'
            if i.cantidad > 1 else ""
        )
        filas.append([
            _p(str(i.cantidad)),
            _p(f"{escape(i.nombre)}{ref}"),
            _p(pesos(i.subtotal_base), DERECHA),
            _p(f"{pesos(i.subtotal_iva)}<br/><font size='7.5' color='#5c5c63'>{i.iva_porcentaje} %</font>", DERECHA),
            _p(f"{pesos(i.subtotal)}{unitario}", DERECHA),
        ])
    items = Table(filas, colWidths=[14 * mm, ancho - 14 * mm - 3 * 30 * mm, 30 * mm, 30 * mm, 30 * mm], repeatRows=1)
    items.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), FONDO),
        ("LINEBELOW", (0, 0), (-1, 0), 1, NEGRO),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINEA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    partes += [items, Spacer(1, 4 * mm)]

    # Totales
    totales = Table(
        [
            [_p("Subtotal sin IVA", DERECHA), _p(pesos(pedido.subtotal), DERECHA)],
            [_p("IVA", DERECHA), _p(pesos(pedido.iva), DERECHA)],
            [_p("<b>TOTAL PAGADO</b>", DERECHA), _p(f"<b>{pesos(pedido.total)}</b>", DERECHA)],
        ],
        colWidths=[ancho - 40 * mm, 40 * mm],
    )
    totales.setStyle(TableStyle([
        ("LINEABOVE", (0, 2), (-1, 2), 1, NEGRO),
        ("TOPPADDING", (0, 2), (-1, 2), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    partes += [totales, Spacer(1, 10 * mm)]

    # Pie: aviso legal y botón opcional de WhatsApp
    enlace = escape(whatsapp.enlace_consulta(pedido))
    partes += [
        _p(f'<link href="{enlace}" color="#128c4a"><u>Preguntar por mi pedido por WhatsApp</u></link>', TEXTO),
        Spacer(1, 4 * mm),
        _p("Este documento es un comprobante de venta y no reemplaza la factura electrónica. "
           "Los precios incluyen IVA.", PEQUENO),
        _p(f"Garantía y cambios: escríbenos al {escape(t['telefono_visible'])} indicando el pedido {pedido.codigo}.", PEQUENO),
    ]

    doc.build(partes)
    return buf.getvalue()


def respuesta(pedido, descargar=True):
    """HttpResponse con el PDF. 404 si el pedido no está pagado."""
    try:
        contenido = generar(pedido)
    except NoPagado:
        raise Http404("El comprobante solo existe para pedidos pagados.")
    r = HttpResponse(contenido, content_type="application/pdf")
    modo = "attachment" if descargar else "inline"
    r["Content-Disposition"] = f'{modo}; filename="{nombre_archivo(pedido)}"'
    r["Cache-Control"] = "private, no-store"
    return r
