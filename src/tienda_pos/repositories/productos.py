"""Acceso a datos de productos.

Esta capa solo traduce entre filas de SQLite y objetos del dominio. No valida reglas de
negocio ni decide permisos: de eso se encarga `services/`. Mantener la frontera limpia es lo
que permitiría cambiar SQLite por un servidor sin tocar la lógica.
"""

from __future__ import annotations

import sqlite3

from ..domain.errors import ProductoDuplicado
from ..domain.models import Producto
from ..utils.texto import patron_like

_COLUMNAS = (
    "id, codigo_barras, nombre, precio_clp, stock, activo, creado_en, actualizado_en, por_peso, "
    "es_cigarro, categoria_id, stock_minimo"
)


def _a_producto(fila: sqlite3.Row) -> Producto:
    return Producto(
        id=fila["id"],
        codigo_barras=fila["codigo_barras"],
        nombre=fila["nombre"],
        precio_clp=fila["precio_clp"],
        stock=fila["stock"],
        activo=bool(fila["activo"]),
        creado_en=fila["creado_en"],
        actualizado_en=fila["actualizado_en"],
        por_peso=bool(fila["por_peso"]),
        es_cigarro=bool(fila["es_cigarro"]),
        categoria_id=fila["categoria_id"],
        stock_minimo=fila["stock_minimo"],
    )


def obtener_por_codigo(
    conexion: sqlite3.Connection, codigo: str, incluir_inactivos: bool = False
) -> Producto | None:
    """Busca por código de barras exacto. Es la consulta más usada del sistema."""
    sql = f"SELECT {_COLUMNAS} FROM producto WHERE codigo_barras = ?"
    if not incluir_inactivos:
        sql += " AND activo = 1"
    fila = conexion.execute(sql, (codigo,)).fetchone()
    return _a_producto(fila) if fila else None


def obtener_por_id(conexion: sqlite3.Connection, producto_id: int) -> Producto | None:
    fila = conexion.execute(
        f"SELECT {_COLUMNAS} FROM producto WHERE id = ?", (producto_id,)
    ).fetchone()
    return _a_producto(fila) if fila else None


def buscar_por_nombre(
    conexion: sqlite3.Connection, texto: str, limite: int = 50
) -> list[Producto]:
    """Búsqueda parcial por nombre, sin distinguir mayúsculas ni tildes.

    Es el recurso del cajero cuando el código de barras está borrado o el producto no lo
    trae impreso. El patrón se pasa como parámetro, nunca concatenado, para que un nombre
    con comillas no rompa la consulta.
    """
    patron = patron_like(texto)
    filas = conexion.execute(
        f"SELECT {_COLUMNAS} FROM producto "
        "WHERE activo = 1 AND sin_tildes(nombre) LIKE ? ESCAPE '\\' "
        "ORDER BY nombre COLLATE NOCASE LIMIT ?",
        (patron, limite),
    ).fetchall()
    return [_a_producto(f) for f in filas]


def por_peso_mas_vendidos(conexion: sqlite3.Connection, desde: str) -> list[Producto]:
    """Los productos por peso activos, los más vendidos desde `desde` primero (fase 31).

    Se cuentan líneas de venta, no gramos: lo que importa para un acceso rápido es cuántas
    veces se pide, y el pan se pide mucho aunque sea poco peso cada vez. A igual cuenta, por
    nombre. `desde` va en el formato de `venta.fecha_hora`.
    """
    filas = conexion.execute(
        f"SELECT {_COLUMNAS} FROM producto "
        "LEFT JOIN ("
        "    SELECT l.producto_id, COUNT(*) AS veces FROM venta_linea l "
        "    JOIN venta v ON v.id = l.venta_id WHERE v.fecha_hora >= ? "
        "    GROUP BY l.producto_id"
        ") AS vendidos ON vendidos.producto_id = producto.id "
        "WHERE activo = 1 AND por_peso = 1 "
        "ORDER BY COALESCE(vendidos.veces, 0) DESC, nombre COLLATE NOCASE",
        (desde,),
    ).fetchall()
    return [_a_producto(f) for f in filas]


def asignar_categoria(
    conexion: sqlite3.Connection, producto_ids: list[int], categoria_id: int | None
) -> None:
    """Pone esa categoría (o ninguna) a esos productos. Debe ir dentro de una transacción."""
    conexion.executemany(
        "UPDATE producto SET categoria_id = ?, actualizado_en = datetime('now', 'localtime') "
        "WHERE id = ?",
        [(categoria_id, producto_id) for producto_id in producto_ids],
    )


def fijar_stock_minimo(
    conexion: sqlite3.Connection, producto_ids: list[int], minimo: int | None
) -> None:
    """El mínimo propio de esos productos; None vuelve al general. Dentro de una transacción."""
    conexion.executemany(
        "UPDATE producto SET stock_minimo = ?, actualizado_en = datetime('now', 'localtime') "
        "WHERE id = ?",
        [(minimo, producto_id) for producto_id in producto_ids],
    )


def para_reponer(conexion: sqlite3.Connection, minimo: int) -> list[Producto]:
    """Los productos activos por unidad con su mínimo o menos en stock (fase 32).

    Cada uno con el suyo; los que no tienen, con `minimo`, el general.

    Los por peso no entran: su stock son gramos que nadie pesa al recibir (D-037), y no avisa de
    nada. Ordenados por categoría, los sin categoría al final, y por nombre.
    """
    filas = conexion.execute(
        f"SELECT {_COLUMNAS} FROM producto "
        "WHERE activo = 1 AND por_peso = 0 AND stock <= COALESCE(stock_minimo, ?) "
        "ORDER BY categoria_id IS NULL, "
        "(SELECT nombre FROM categoria WHERE categoria.id = producto.categoria_id) COLLATE NOCASE, "
        "nombre COLLATE NOCASE",
        (minimo,),
    ).fetchall()
    return [_a_producto(f) for f in filas]


def listar(conexion: sqlite3.Connection, incluir_inactivos: bool = False) -> list[Producto]:
    sql = f"SELECT {_COLUMNAS} FROM producto"
    if not incluir_inactivos:
        sql += " WHERE activo = 1"
    sql += " ORDER BY nombre"
    return [_a_producto(f) for f in conexion.execute(sql).fetchall()]


def contar(conexion: sqlite3.Connection) -> int:
    return int(conexion.execute("SELECT COUNT(*) FROM producto WHERE activo = 1").fetchone()[0])


def crear(conexion: sqlite3.Connection, producto: Producto) -> Producto:
    """Inserta un producto y devuelve una copia con su id asignado.

    Raises:
        ProductoDuplicado: si el código de barras ya existe. Se traduce el error de SQLite a
            un error del dominio para que la interfaz no tenga que interpretar mensajes de
            la base de datos.
    """
    try:
        cursor = conexion.execute(
            "INSERT INTO producto (codigo_barras, nombre, precio_clp, stock, activo, por_peso, "
            "es_cigarro) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                producto.codigo_barras,
                producto.nombre,
                producto.precio_clp,
                producto.stock,
                int(producto.activo),
                int(producto.por_peso),
                int(producto.es_cigarro),
            ),
        )
    except sqlite3.IntegrityError as exc:
        if "codigo_barras" in str(exc) or "UNIQUE" in str(exc).upper():
            raise ProductoDuplicado(producto.codigo_barras) from exc
        raise
    producto.id = int(cursor.lastrowid)
    return producto


def actualizar(conexion: sqlite3.Connection, producto: Producto) -> None:
    """Guarda los cambios de un producto existente."""
    try:
        conexion.execute(
            "UPDATE producto SET codigo_barras = ?, nombre = ?, precio_clp = ?, stock = ?, "
            "activo = ?, por_peso = ?, es_cigarro = ?, actualizado_en = datetime('now', 'localtime') "
            "WHERE id = ?",
            (
                producto.codigo_barras,
                producto.nombre,
                producto.precio_clp,
                producto.stock,
                int(producto.activo),
                int(producto.por_peso),
                int(producto.es_cigarro),
                producto.id,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ProductoDuplicado(producto.codigo_barras) from exc


def desactivar(conexion: sqlite3.Connection, producto_id: int) -> None:
    """Baja lógica.

    No se borra la fila porque las ventas históricas la referencian: borrarla dejaría el
    historial huérfano. Un producto desactivado desaparece de las búsquedas pero su pasado
    sigue siendo consultable.
    """
    conexion.execute(
        "UPDATE producto SET activo = 0, actualizado_en = datetime('now', 'localtime') "
        "WHERE id = ?",
        (producto_id,),
    )


def ultimo_codigo_interno(conexion: sqlite3.Connection, prefijo: str) -> str | None:
    """El mayor código interno ya dado: `prefijo` seguido de seis cifras (D-037)."""
    fila = conexion.execute(
        "SELECT codigo_barras FROM producto WHERE codigo_barras GLOB ? "
        "ORDER BY codigo_barras DESC LIMIT 1",
        (prefijo + "[0-9]" * 6,),
    ).fetchone()
    return fila["codigo_barras"] if fila else None


def descontar_stock(
    conexion: sqlite3.Connection, producto_id: int, cantidad: int, sin_bajar_de_cero: bool = False
) -> None:
    """Resta del stock (unidades, o gramos si es por peso). Dentro de una transacción.

    `sin_bajar_de_cero` es para los productos por peso (D-037): su stock no impide vender,
    porque el pan o el pollo casi nunca se pesan al llegar, y un stock negativo no le diría
    nada útil a nadie.
    """
    if sin_bajar_de_cero:
        conexion.execute(
            "UPDATE producto SET stock = MAX(stock - ?, 0), "
            "actualizado_en = datetime('now', 'localtime') WHERE id = ?",
            (cantidad, producto_id),
        )
        return
    conexion.execute(
        "UPDATE producto SET stock = stock - ?, "
        "actualizado_en = datetime('now', 'localtime') WHERE id = ?",
        (cantidad, producto_id),
    )
