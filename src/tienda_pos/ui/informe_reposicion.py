"""El informe de reposición en PDF (fases 32 y 34): lo que tiene el mínimo de stock o menos.

Lo pidió el cliente: un documento con los productos que se acaban, cuánto queda de cada uno y sus
proveedores, para hacer el pedido. Una sola tabla, por categoría, con una columna en blanco para
anotar a mano cuánto se pide, y al final los datos de contacto de los proveedores del pedido.

**Sobrio a propósito** (Santiago, 2026-12-14): como una factura, en blanco y negro, sin logotipo,
colores ni recuadros. Se imprime en cualquier impresora, se fotocopia y se lee igual. Lo que se
acabó (cero o menos) va en negrita, no en rojo.

Se arma con `QTextDocument` y `QPdfWriter`, que vienen con Qt: ni una dependencia más en el
ejecutable. Las páginas se pintan a mano, una por una, para poner en cada una el número de
página; el contenido lo pagina el propio `QTextDocument`, que repite la fila de títulos de la
tabla en cada hoja. Se guarda en Documentos, en una carpeta del negocio, y se abre con el visor de
PDF de Windows, desde donde se imprime.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, QStandardPaths, Qt, QUrl
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QColor,
    QDesktopServices,
    QFont,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
    QTextDocument,
)

from ..config import NOMBRE_COMERCIAL, RUBRO_COMERCIAL
from ..domain.models import Producto, Proveedor

SIN_CATEGORIA = "Sin categoría"

#: Negro para todo; un gris neutro solo para las líneas finas entre filas.
_NEGRO = "#000000"
_LINEA = "#b0b0b0"

_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
#: Alto del pie de cada página, en píxeles a 96 ppp, debajo del contenido.
_ALTO_PIE = 26


def carpeta_de_informes() -> Path:
    """Documentos\\Punto y Fama: donde el dueño lo encuentra sin buscar."""
    documentos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(documentos or Path.home()) / NOMBRE_COMERCIAL


def agrupar(
    productos: list[Producto], categorias: dict[int, str]
) -> list[tuple[str, list[Producto]]]:
    """Por categoría, en el orden en que vienen (el servicio ya los ordena), los sin categoría
    al final."""
    grupos: dict[str, list[Producto]] = {}
    for producto in productos:
        nombre = categorias.get(producto.categoria_id) if producto.categoria_id else None
        grupos.setdefault(nombre or SIN_CATEGORIA, []).append(producto)
    orden = [n for n in grupos if n != SIN_CATEGORIA]
    if SIN_CATEGORIA in grupos:
        orden.append(SIN_CATEGORIA)
    return [(nombre, grupos[nombre]) for nombre in orden]


def fecha_larga(momento: datetime) -> str:
    """"14 de diciembre de 2026, 09:12": en un papel que se archiva, la fecha se lee entera."""
    return (
        f"{momento.day} de {_MESES[momento.month - 1]} de {momento.year}, "
        f"{momento.strftime('%H:%M')}"
    )


def _minimo(producto: Producto, general: int) -> str:
    """El mínimo con que entró: el suyo, o el general."""
    return str(producto.stock_minimo if producto.stock_minimo is not None else general)


def _texto(valor: str) -> str:
    """Escapado, con los saltos de línea de una descripción como saltos de verdad."""
    return "<br>".join(escape(linea) for linea in valor.splitlines())


def _titulos(columnas: tuple[tuple[str, str, str], ...]) -> str:
    """La fila de títulos de una tabla: negrita y una línea negra debajo."""
    estilo = f"font-weight:bold; border-bottom:1px solid {_NEGRO}; padding:4px 5px"
    celdas = "".join(
        f'<th width="{ancho}" align="{lado}" nowrap style="{estilo}">{texto}</th>'
        for ancho, lado, texto in columnas
    )
    return f"<tr>{celdas}</tr>"


_COLUMNAS_PRODUCTOS = (
    ("31%", "left", "Producto"),
    ("21%", "left", "Proveedor"),
    ("17%", "left", "Código"),
    ("9%", "right", "Quedan"),
    ("9%", "right", "Mínimo"),
    ("13%", "left", "Pedido"),
)
_COLUMNAS_CONTACTOS = (
    ("30%", "left", "Proveedor"),
    ("19%", "left", "Contacto"),
    ("17%", "left", "Teléfono"),
    ("23%", "left", "Correo"),
    ("11%", "right", "A reponer"),
)


def _tabla_de_productos(
    grupos: list[tuple[str, list[Producto]]], minimo: int, proveedores: dict[int, list[str]]
) -> str:
    """Una sola tabla, con una fila de título por categoría. Los títulos de las columnas se
    repiten arriba de cada hoja."""
    celda = f"padding:4px 5px; border-bottom:1px solid {_LINEA}"
    filas: list[str] = []
    for nombre, grupo in grupos:
        filas.append(
            f'<tr><td colspan="6" style="padding:12px 5px 4px 5px; font-weight:bold; '
            f'border-bottom:1px solid {_NEGRO}">{escape(nombre)} ({len(grupo)})</td></tr>'
        )
        for producto in grupo:
            quedan = str(producto.stock)
            if producto.stock <= 0:
                # Lo que se acabó, en negrita: es lo primero que hay que pedir.
                quedan = f"<b>{quedan}</b>"
            nombres = ", ".join(proveedores.get(producto.id, []))
            filas.append(
                "<tr>"
                f'<td style="{celda}">{escape(producto.nombre)}</td>'
                f'<td style="{celda}">{escape(nombres) if nombres else "Sin proveedor"}</td>'
                f'<td nowrap style="{celda}">{escape(producto.codigo_barras)}</td>'
                f'<td align="right" style="{celda}">{quedan}</td>'
                f'<td align="right" style="{celda}">{_minimo(producto, minimo)}</td>'
                f'<td style="{celda}"></td>'
                "</tr>"
            )
    return (
        '<table width="100%" cellspacing="0" cellpadding="0">'
        f"<thead>{_titulos(_COLUMNAS_PRODUCTOS)}</thead>{''.join(filas)}</table>"
    )


def _seccion_de_contactos(
    productos: list[Producto], proveedores: dict[int, list[str]], fichas: list[Proveedor]
) -> str:
    """Los datos de contacto de cada proveedor que aparece en el informe, con cuántos productos
    suyos hay que reponer. Los que no tienen nada que reponer no salen: el papel es para hacer
    este pedido."""
    cuantos: dict[str, int] = {}
    for producto in productos:
        for nombre in proveedores.get(producto.id, []):
            cuantos[nombre] = cuantos.get(nombre, 0) + 1
    presentes = [f for f in fichas if f.nombre in cuantos]
    sin_proveedor = sum(1 for p in productos if not proveedores.get(p.id))
    if not presentes and not sin_proveedor:
        return ""

    partes = [_parrafo("<b>Contacto de proveedores</b>", arriba=18)]
    if presentes:
        celda = f"padding:4px 5px; border-bottom:1px solid {_LINEA}"
        filas = []
        for ficha in presentes:
            descripcion = f"<br>{_texto(ficha.descripcion)}" if ficha.descripcion else ""
            filas.append(
                "<tr>"
                f'<td valign="top" style="{celda}"><b>{escape(ficha.nombre)}</b>{descripcion}</td>'
                f'<td valign="top" style="{celda}">{escape(ficha.contacto) or "—"}</td>'
                f'<td valign="top" nowrap style="{celda}">{escape(ficha.telefono) or "—"}</td>'
                f'<td valign="top" style="{celda}">{escape(ficha.correo) or "—"}</td>'
                f'<td valign="top" align="right" style="{celda}">{cuantos[ficha.nombre]}</td>'
                "</tr>"
            )
        partes.append(
            '<table width="100%" cellspacing="0" cellpadding="0">'
            f"<thead>{_titulos(_COLUMNAS_CONTACTOS)}</thead>{''.join(filas)}</table>"
        )
    if sin_proveedor:
        cuales = "1 producto no tiene" if sin_proveedor == 1 else f"{sin_proveedor} productos no tienen"
        partes.append(
            _parrafo(f"{cuales} proveedor asignado. Se asigna en la pantalla Proveedores.", arriba=8)
        )
    return "".join(partes)


def _parrafo(html: str, arriba: int = 0) -> str:
    """Un párrafo dentro de una celda: justo después de una tabla, `QTextDocument` no respeta el
    margen de un párrafo suelto y lo deja pegado."""
    return (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td style="padding-top:{arriba}px">{html}</td></tr></table>'
    )


def html_del_informe(
    productos: list[Producto],
    categorias: dict[int, str],
    minimo: int,
    ahora: datetime,
    proveedores: dict[int, list[str]] | None = None,
    fichas: list[Proveedor] | None = None,
    preparado_por: str | None = None,
) -> str:
    """El informe en HTML, para `QTextDocument`.

    `proveedores`: los nombres de los proveedores de cada producto, por id (fase 33). `fichas`:
    los proveedores con sus datos de contacto (fase 34), para la sección del final.
    """
    proveedores = proveedores or {}
    grupos = agrupar(productos, categorias)
    agotados = sum(1 for p in productos if p.stock <= 0)
    sin_proveedor = sum(1 for p in productos if not proveedores.get(p.id))
    preparado = f"<br>Preparado por: {escape(preparado_por)}" if preparado_por else ""

    cabecera = f"""
<table width="100%" cellspacing="0" cellpadding="0"><tr>
  <td valign="top" style="border-bottom:1px solid {_NEGRO}; padding-bottom:8px">
    <span style="font-size:13pt; font-weight:bold">{escape(NOMBRE_COMERCIAL)}</span><br>
    {escape(RUBRO_COMERCIAL)}
  </td>
  <td valign="top" align="right" style="border-bottom:1px solid {_NEGRO}; padding-bottom:8px">
    <span style="font-size:13pt; font-weight:bold">Informe de reposición</span><br>
    Fecha: {fecha_larga(ahora)}{preparado}
  </td>
</tr></table>
"""
    resumen = _parrafo(
        f"Productos por reponer: <b>{len(productos)}</b> &nbsp;&nbsp;·&nbsp;&nbsp; "
        f"Sin stock: <b>{agotados}</b> &nbsp;&nbsp;·&nbsp;&nbsp; "
        f"Sin proveedor: <b>{sin_proveedor}</b><br>"
        f"Salen los productos con su stock mínimo o menos. El mínimo general es {minimo}; "
        "algunos productos tienen el suyo. Anote en «Pedido» cuánto se pide.",
        arriba=8,
    )
    tabla = _tabla_de_productos(grupos, minimo, proveedores)
    nota = (
        _parrafo(
            "Un número negativo es mercadería vendida sin estar cargada en el stock: conviene "
            "contarla y corregirla en Productos.",
            arriba=8,
        )
        if any(p.stock < 0 for p in productos)
        else ""
    )
    contactos = _seccion_de_contactos(productos, proveedores, fichas or [])
    return f"""
<html><head><style>
  body {{ font-family: Arial, 'Segoe UI', sans-serif; font-size: 9pt; color: {_NEGRO}; }}
</style></head><body>
{cabecera}{resumen}<br>{tabla}{nota}{contactos}
</body></html>
"""


def generar_pdf(
    productos: list[Producto],
    categorias: dict[int, str],
    minimo: int,
    carpeta: Path | None = None,
    ahora: datetime | None = None,
    proveedores: dict[int, list[str]] | None = None,
    fichas: list[Proveedor] | None = None,
    preparado_por: str | None = None,
) -> Path:
    """Escribe el PDF y devuelve dónde quedó. No lo abre: eso lo decide quien llama."""
    ahora = ahora or datetime.now()
    carpeta = carpeta or carpeta_de_informes()
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"Reposición {ahora.strftime('%Y-%m-%d %H%M')}.pdf"

    escritor = QPdfWriter(str(destino))
    escritor.setTitle(f"Informe de reposición · {NOMBRE_COMERCIAL}")
    escritor.setCreator(NOMBRE_COMERCIAL)
    escritor.setResolution(96)
    disposicion = QPageLayout(
        QPageSize(QPageSize.PageSizeId.A4),
        QPageLayout.Orientation.Portrait,
        QMarginsF(15, 15, 15, 12),
        QPageLayout.Unit.Millimeter,
    )
    escritor.setPageLayout(disposicion)
    util = disposicion.paintRectPixels(96)
    ancho, alto = float(util.width()), float(util.height() - _ALTO_PIE)

    documento = QTextDocument()
    documento.documentLayout().setPaintDevice(escritor)
    documento.setDocumentMargin(0)
    documento.setHtml(
        html_del_informe(productos, categorias, minimo, ahora, proveedores, fichas, preparado_por)
    )
    documento.setPageSize(QSizeF(ancho, alto))

    paginas = documento.pageCount()
    pie = f"{NOMBRE_COMERCIAL} · Informe de reposición · {ahora.strftime('%d/%m/%Y %H:%M')}"
    pintor = QPainter(escritor)
    try:
        for pagina in range(paginas):
            if pagina:
                escritor.newPage()
            # El contenido de esta página: el documento entero, corrido hacia arriba y recortado.
            pintor.save()
            recorte = QRectF(0, pagina * alto, ancho, alto)
            pintor.translate(0, -pagina * alto)
            pintor.setClipRect(recorte)
            contexto = QAbstractTextDocumentLayout.PaintContext()
            contexto.clip = recorte
            documento.documentLayout().draw(pintor, contexto)
            pintor.restore()
            _pintar_pie(pintor, ancho, alto, pie, f"Página {pagina + 1} de {paginas}")
    finally:
        pintor.end()
    return destino


def _pintar_pie(pintor: QPainter, ancho: float, alto: float, izquierda: str, derecha: str) -> None:
    pintor.save()
    letra = QFont("Arial")
    letra.setPointSizeF(7.5)
    pintor.setFont(letra)
    pintor.setPen(QPen(QColor(_NEGRO)))
    caja = QRectF(0, alto + 6, ancho, _ALTO_PIE - 6)
    pintor.drawText(caja, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), izquierda)
    pintor.drawText(caja, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), derecha)
    pintor.restore()


def abrir(ruta: Path) -> bool:
    """Lo abre con el visor de PDF de Windows, desde donde se imprime."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
