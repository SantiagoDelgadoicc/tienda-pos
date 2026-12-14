"""El informe de reposición en PDF (fase 32): lo que tiene el mínimo de stock o menos.

Lo pidió el cliente: un documento con los productos que se acaban, cuánto queda de cada uno,
para hacer el pedido. Sale agrupado por categoría y con una columna en blanco para anotar a mano
cuánto se pide. Los proveedores quedaron por decidir (ver `docs/PLAN.md`, fase 32).

Se arma con `QTextDocument` y `QPdfWriter`, que vienen con Qt: ni una dependencia más en el
ejecutable. Se guarda en Documentos, en una carpeta del negocio, y se abre con el visor de PDF
de Windows, desde donde se imprime.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF, QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPageSize, QPdfWriter, QTextDocument

from ..config import NOMBRE_COMERCIAL
from ..domain.models import Producto

SIN_CATEGORIA = "Sin categoría"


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


def _minimo(producto: Producto, general: int) -> str:
    """El mínimo con que entró: el suyo, o el general."""
    return str(producto.stock_minimo if producto.stock_minimo is not None else general)


def html_del_informe(
    productos: list[Producto],
    categorias: dict[int, str],
    minimo: int,
    ahora: datetime,
    proveedores: dict[int, list[str]] | None = None,
) -> str:
    """`proveedores`: los nombres de los proveedores de cada producto, por id (fase 33). Van en
    una columna, separados por comas; el informe sigue agrupado por categoría."""
    proveedores = proveedores or {}
    filas: list[str] = []
    for nombre, grupo in agrupar(productos, categorias):
        filas.append(
            f'<tr><td colspan="6" class="grupo">{escape(nombre)} '
            f'<span class="cuenta">({len(grupo)})</span></td></tr>'
        )
        for producto in grupo:
            # Atributos y estilo en línea: el motor de texto de Qt ignora parte del CSS de clases.
            negativo = ' style="color:#b91c1c; font-weight:bold"' if producto.stock < 0 else ""
            filas.append(
                "<tr>"
                f"<td>{escape(producto.nombre)}</td>"
                f'<td class="proveedor">{escape(", ".join(proveedores.get(producto.id, [])))}</td>'
                f'<td class="codigo" nowrap>{escape(producto.codigo_barras)}</td>'
                f'<td align="right"{negativo}>{producto.stock}</td>'
                f'<td align="right" class="codigo">{_minimo(producto, minimo)}</td>'
                '<td class="pedido"></td>'
                "</tr>"
            )
    negativos = any(p.stock < 0 for p in productos)
    nota = (
        "<p class='nota'>Un número negativo es mercadería vendida sin estar cargada en el stock: "
        "conviene contarla y corregirla en Productos.</p>"
        if negativos
        else ""
    )
    return f"""
<html><head><style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 10pt; color: #1c1917; }}
  h1 {{ font-size: 16pt; margin: 0; }}
  .sub {{ color: #57534e; margin: 2px 0 12px 0; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th {{ text-align: left; font-size: 8.5pt; color: #57534e; border-bottom: 1px solid #a8a29e;
        padding: 4px 6px; }}
  td {{ padding: 4px 6px; border-bottom: 1px solid #e7e5e4; }}
  td.grupo {{ font-weight: bold; font-size: 11pt; padding-top: 12px; border-bottom: 1px solid #a8a29e; }}
  .cuenta {{ font-weight: normal; color: #57534e; }}
  td.codigo {{ color: #57534e; font-size: 8.5pt; }}
  td.numero, th.numero {{ text-align: right; }}
  td.negativo {{ color: #b91c1c; font-weight: bold; }}
  td.pedido {{ border-bottom: 1px solid #a8a29e; }}
  td.proveedor {{ font-size: 8.5pt; }}
  .nota {{ color: #57534e; font-size: 8.5pt; margin-top: 12px; }}
</style></head><body>
  <h1>Para reponer</h1>
  <p class="sub">{escape(NOMBRE_COMERCIAL)} · {ahora.strftime('%d/%m/%Y %H:%M')} ·
     productos en su mínimo de stock o por debajo (el general: {minimo}) ·
     {len(productos)} en total</p>
  <table width="100%" cellspacing="0" cellpadding="5">
    <tr><th width="30%">Producto</th><th width="20%">Proveedor</th><th width="17%" nowrap>Código</th><th width="10%" align="right" nowrap>Quedan</th><th width="10%" align="right" nowrap>Mínimo</th><th width="13%">Pedido</th></tr>
    {''.join(filas)}
  </table>
  {nota}
</body></html>
"""


def generar_pdf(
    productos: list[Producto],
    categorias: dict[int, str],
    minimo: int,
    carpeta: Path | None = None,
    ahora: datetime | None = None,
    proveedores: dict[int, list[str]] | None = None,
) -> Path:
    """Escribe el PDF y devuelve dónde quedó. No lo abre: eso lo decide quien llama."""
    ahora = ahora or datetime.now()
    carpeta = carpeta or carpeta_de_informes()
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"Reposición {ahora.strftime('%Y-%m-%d %H%M')}.pdf"

    escritor = QPdfWriter(str(destino))
    escritor.setTitle(f"Para reponer · {NOMBRE_COMERCIAL}")
    escritor.setResolution(96)
    escritor.setPageLayout(
        QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Portrait,
            QMarginsF(15, 15, 15, 15),
            QPageLayout.Unit.Millimeter,
        )
    )
    documento = QTextDocument()
    documento.setHtml(html_del_informe(productos, categorias, minimo, ahora, proveedores))
    documento.print_(escritor)
    return destino


def abrir(ruta: Path) -> bool:
    """Lo abre con el visor de PDF de Windows, desde donde se imprime."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
