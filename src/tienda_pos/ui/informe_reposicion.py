"""El informe de reposición en PDF (fases 32 y 34): lo que tiene el mínimo de stock o menos.

Lo pidió el cliente: un documento con los productos que se acaban, cuánto queda de cada uno y sus
proveedores, para hacer el pedido. Sale agrupado por categoría, con una columna en blanco para
anotar a mano cuánto se pide, y termina con la ficha de contacto de cada proveedor que aparece
(fase 34: "un apartado de información de contacto", y que se viera más profesional).

Se arma con `QTextDocument` y `QPdfWriter`, que vienen con Qt: ni una dependencia más en el
ejecutable. Las páginas se pintan a mano, una por una, para poner en cada una el pie con el
número de página; el contenido lo pagina el propio `QTextDocument`, que repite la cabecera de
cada tabla cuando una categoría sigue en la página siguiente. Se guarda en Documentos, en una
carpeta del negocio, y se abre con el visor de PDF de Windows, desde donde se imprime.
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
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
    QTextDocument,
)

from ..config import NOMBRE_COMERCIAL, RUBRO_COMERCIAL, directorio_recursos
from ..domain.models import Producto, Proveedor

SIN_CATEGORIA = "Sin categoría"

# Colores del papel: tinta casi negra, grises cálidos de la piedra de DESIGN.md y el rojo de la
# marca, solo en el filete de la cabecera y en lo que se acabó.
_TINTA = "#1c1917"
_GRIS = "#57534e"
_GRIS_CLARO = "#78716c"
_FILETE = "#d6d3d1"
_FILETE_SUAVE = "#e7e5e4"
_FONDO = "#f5f5f4"
_ROJO_MARCA = "#D10117"
_ROJO = "#b91c1c"

_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
#: Alto del pie de cada página, en píxeles a 96 ppp, debajo del contenido.
_ALTO_PIE = 30
_RECURSO_LOGO = "logo-informe"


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


def _nota(texto: str) -> str:
    """Una nota al pie de una tabla. Va en una celda con relleno porque, justo después de una
    tabla, `QTextDocument` no respeta el margen de un párrafo y lo deja pegado."""
    return (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td style="padding-top:10px; font-size:8.5pt; color:{_GRIS}">{escape(texto)}</td>'
        "</tr></table>"
    )


def _tarjeta(valor: int | str, rotulo: str, color: str = _TINTA) -> str:
    return (
        f'<td bgcolor="{_FONDO}" style="padding:8px 12px">'
        f'<span style="font-size:17pt; font-weight:bold; color:{color}">{valor}</span><br>'
        f'<span style="font-size:8pt; color:{_GRIS}">{escape(rotulo)}</span></td>'
    )


def _fila_de_titulos(columnas: tuple[tuple[str, str, str], ...]) -> str:
    estilo = (
        f"font-size:7.5pt; font-weight:bold; color:{_GRIS}; "
        f"border-bottom:1px solid {_FILETE}; padding:5px 6px"
    )
    celdas = "".join(
        f'<th width="{ancho}" align="{lado}" bgcolor="{_FONDO}" nowrap style="{estilo}">{texto}</th>'
        for ancho, lado, texto in columnas
    )
    return f"<tr>{celdas}</tr>"


_COLUMNAS_PRODUCTOS = (
    ("29%", "left", "PRODUCTO"),
    ("21%", "left", "PROVEEDOR"),
    ("17%", "left", "CÓDIGO"),
    ("10%", "right", "QUEDAN"),
    ("10%", "right", "MÍNIMO"),
    ("13%", "left", "PEDIDO"),
)
_COLUMNAS_CONTACTOS = (
    ("30%", "left", "PROVEEDOR"),
    ("19%", "left", "CONTACTO"),
    ("17%", "left", "TELÉFONO"),
    ("21%", "left", "CORREO"),
    ("13%", "right", "A REPONER"),
)


def _tabla_de_categoria(
    nombre: str, grupo: list[Producto], minimo: int, proveedores: dict[int, list[str]]
) -> str:
    """Una tabla por categoría. Su título va dentro de la cabecera de la tabla: así nunca queda
    solo al pie de una página, y se repite arriba si la categoría sigue en la siguiente."""
    cuenta = "1 producto" if len(grupo) == 1 else f"{len(grupo)} productos"
    titulo = (
        '<tr><th colspan="6" align="left" style="padding:14px 6px 6px 6px">'
        f'<span style="font-size:12pt; font-weight:bold; color:{_TINTA}">{escape(nombre)}</span>'
        f'<span style="font-size:9pt; font-weight:normal; color:{_GRIS_CLARO}">'
        f"&nbsp;&nbsp;·&nbsp;&nbsp;{cuenta}</span></th></tr>"
    )
    filas: list[str] = []
    celda = f"padding:6px; border-bottom:1px solid {_FILETE_SUAVE}"
    for producto in grupo:
        # Lo que se acabó (cero o menos) va en rojo: es lo primero que hay que pedir.
        if producto.stock <= 0:
            quedan = f'<span style="color:{_ROJO}; font-weight:bold">{producto.stock}</span>'
        else:
            quedan = str(producto.stock)
        nombres = ", ".join(proveedores.get(producto.id, []))
        proveedor = (
            escape(nombres)
            if nombres
            else f'<span style="font-size:8.5pt; color:{_GRIS_CLARO}">Sin proveedor</span>'
        )
        filas.append(
            "<tr>"
            f'<td style="{celda}">{escape(producto.nombre)}</td>'
            f'<td style="{celda}; font-size:8.5pt">{proveedor}</td>'
            f'<td nowrap style="{celda}; font-size:8.5pt; color:{_GRIS}">'
            f"{escape(producto.codigo_barras)}</td>"
            f'<td align="right" style="{celda}">{quedan}</td>'
            f'<td align="right" style="{celda}; color:{_GRIS}">{_minimo(producto, minimo)}</td>'
            '<td style="padding:6px; border-bottom:1px solid #a8a29e"></td>'
            "</tr>"
        )
    return (
        '<table width="100%" cellspacing="0" cellpadding="0">'
        f"<thead>{titulo}{_fila_de_titulos(_COLUMNAS_PRODUCTOS)}</thead>"
        f"{''.join(filas)}</table>"
    )


def _seccion_de_contactos(
    productos: list[Producto], proveedores: dict[int, list[str]], fichas: list[Proveedor]
) -> str:
    """La ficha de cada proveedor que aparece en el informe, con cuántos productos suyos hay que
    reponer. Los que no tienen nada que reponer no salen: el papel es para hacer este pedido."""
    cuantos: dict[str, int] = {}
    for producto in productos:
        for nombre in proveedores.get(producto.id, []):
            cuantos[nombre] = cuantos.get(nombre, 0) + 1
    presentes = [f for f in fichas if f.nombre in cuantos]
    sin_proveedor = sum(1 for p in productos if not proveedores.get(p.id))
    if not presentes and not sin_proveedor:
        return ""

    titulo = (
        '<tr><th colspan="5" align="left" style="padding:22px 6px 8px 6px">'
        f'<span style="font-size:13pt; font-weight:bold; color:{_TINTA}">'
        "Contacto de proveedores</span><br>"
        f'<span style="font-size:8.5pt; font-weight:normal; color:{_GRIS}">'
        "Los proveedores de los productos de este informe.</span></th></tr>"
    )
    partes: list[str] = []
    if presentes:
        celda = f"padding:7px 6px; border-bottom:1px solid {_FILETE_SUAVE}"
        vacio = f'<span style="color:{_GRIS_CLARO}">—</span>'
        filas = []
        for ficha in presentes:
            descripcion = (
                f'<br><span style="font-size:8pt; color:{_GRIS}">{_texto(ficha.descripcion)}</span>'
                if ficha.descripcion
                else ""
            )
            filas.append(
                "<tr>"
                f'<td valign="top" style="{celda}"><b>{escape(ficha.nombre)}</b>{descripcion}</td>'
                f'<td valign="top" style="{celda}; font-size:9pt">{escape(ficha.contacto) or vacio}</td>'
                f'<td valign="top" nowrap style="{celda}; font-size:9pt">'
                f"{escape(ficha.telefono) or vacio}</td>"
                f'<td valign="top" style="{celda}; font-size:8.5pt">{escape(ficha.correo) or vacio}</td>'
                f'<td valign="top" align="right" style="{celda}">{cuantos[ficha.nombre]}</td>'
                "</tr>"
            )
        partes.append(
            '<table width="100%" cellspacing="0" cellpadding="0">'
            f"<thead>{titulo}{_fila_de_titulos(_COLUMNAS_CONTACTOS)}</thead>"
            f"{''.join(filas)}</table>"
        )
    else:
        partes.append(f'<table width="100%" cellspacing="0" cellpadding="0">{titulo}</table>')
    if sin_proveedor:
        cuales = "1 producto no tiene" if sin_proveedor == 1 else f"{sin_proveedor} productos no tienen"
        partes.append(
            _nota(f"{cuales} proveedor asignado. Se asigna en la pantalla Proveedores del programa.")
        )
    return "".join(partes)


def html_del_informe(
    productos: list[Producto],
    categorias: dict[int, str],
    minimo: int,
    ahora: datetime,
    proveedores: dict[int, list[str]] | None = None,
    fichas: list[Proveedor] | None = None,
    preparado_por: str | None = None,
    con_logo: bool = False,
) -> str:
    """El informe en HTML, para `QTextDocument`.

    `proveedores`: los nombres de los proveedores de cada producto, por id (fase 33). `fichas`:
    los proveedores con sus datos de contacto (fase 34), para la sección del final.
    """
    proveedores = proveedores or {}
    grupos = agrupar(productos, categorias)
    agotados = sum(1 for p in productos if p.stock <= 0)
    sin_proveedor = sum(1 for p in productos if not proveedores.get(p.id))

    logo = (
        f'<td width="62" valign="middle"><img src="{_RECURSO_LOGO}" width="54" height="54"></td>'
        if con_logo
        else ""
    )
    preparado = (
        f'<br><span style="font-size:8.5pt; color:{_GRIS}">Preparado por {escape(preparado_por)}</span>'
        if preparado_por
        else ""
    )
    cabecera = f"""
<table width="100%" cellspacing="0" cellpadding="0"><tr>
  {logo}
  <td valign="middle" style="padding-left:4px">
    <span style="font-size:17pt; font-weight:bold; color:{_TINTA}">{escape(NOMBRE_COMERCIAL)}</span><br>
    <span style="font-size:9pt; color:{_GRIS_CLARO}">{escape(RUBRO_COMERCIAL)}</span>
  </td>
  <td align="right" valign="middle">
    <span style="font-size:15pt; font-weight:bold; color:{_TINTA}">Informe de reposición</span><br>
    <span style="font-size:9pt; color:{_GRIS}">{fecha_larga(ahora)}</span>{preparado}
  </td>
</tr></table>
<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:10px"><tr>
  <td style="border-bottom:2px solid {_ROJO_MARCA}; font-size:2pt">&nbsp;</td>
</tr></table>
"""
    tarjetas = (
        '<table width="100%" cellspacing="6" cellpadding="0" style="margin-top:8px"><tr>'
        + _tarjeta(len(productos), "por reponer")
        + _tarjeta(agotados, "sin stock", _ROJO if agotados else _TINTA)
        + _tarjeta(len(grupos), "categoría" if len(grupos) == 1 else "categorías")
        + _tarjeta(sin_proveedor, "sin proveedor")
        + "</tr></table>"
    )
    explicacion = (
        f'<p style="margin-top:6px; font-size:8.5pt; color:{_GRIS}">'
        f"Productos con su stock mínimo o menos (el mínimo general es {minimo}; algunos productos "
        "tienen el suyo). Anote en <b>Pedido</b> cuánto se pide de cada uno.</p>"
    )
    tablas = "".join(
        _tabla_de_categoria(nombre, grupo, minimo, proveedores) for nombre, grupo in grupos
    )
    negativos = any(p.stock < 0 for p in productos)
    nota = (
        _nota(
            "Un número negativo es mercadería vendida sin estar cargada en el stock: conviene "
            "contarla y corregirla en Productos."
        )
        if negativos
        else ""
    )
    contactos = _seccion_de_contactos(productos, proveedores, fichas or [])
    return f"""
<html><head><style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.5pt; color: {_TINTA}; }}
</style></head><body>
{cabecera}{tarjetas}{explicacion}{tablas}{nota}{contactos}
</body></html>
"""


def _logo() -> QImage | None:
    try:
        ruta = directorio_recursos() / "logo.png"
        imagen = QImage(str(ruta)) if ruta.exists() else QImage()
    except OSError:
        return None
    return None if imagen.isNull() else imagen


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
        QMarginsF(16, 14, 16, 12),
        QPageLayout.Unit.Millimeter,
    )
    escritor.setPageLayout(disposicion)
    util = disposicion.paintRectPixels(96)
    ancho, alto = float(util.width()), float(util.height() - _ALTO_PIE)

    logo = _logo()
    documento = QTextDocument()
    documento.documentLayout().setPaintDevice(escritor)
    documento.setDocumentMargin(0)
    if logo is not None:
        documento.addResource(
            QTextDocument.ResourceType.ImageResource, QUrl(_RECURSO_LOGO), logo
        )
    documento.setHtml(
        html_del_informe(
            productos,
            categorias,
            minimo,
            ahora,
            proveedores,
            fichas,
            preparado_por,
            con_logo=logo is not None,
        )
    )
    documento.setPageSize(QSizeF(ancho, alto))

    paginas = documento.pageCount()
    pie = f"{NOMBRE_COMERCIAL}  ·  Informe de reposición  ·  {ahora.strftime('%d/%m/%Y %H:%M')}"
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
    pintor.setPen(QPen(QColor(_FILETE), 1))
    y = alto + 10
    pintor.drawLine(0, int(y), int(ancho), int(y))
    letra = QFont("Segoe UI")
    letra.setPointSizeF(7.5)
    pintor.setFont(letra)
    pintor.setPen(QColor(_GRIS_CLARO))
    caja = QRectF(0, y + 4, ancho, _ALTO_PIE - 14)
    pintor.drawText(caja, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), izquierda)
    pintor.drawText(caja, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), derecha)
    pintor.restore()


def abrir(ruta: Path) -> bool:
    """Lo abre con el visor de PDF de Windows, desde donde se imprime."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
