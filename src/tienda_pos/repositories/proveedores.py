"""Acceso a datos de los proveedores y de qué productos trae cada uno (fase 33)."""

from __future__ import annotations

import sqlite3

from ..domain.errors import DatosInvalidos
from ..domain.models import Proveedor


_CAMPOS = "v.id, v.nombre, v.telefono, v.contacto, v.correo, v.descripcion"


def _desde_fila(fila: sqlite3.Row, productos: int = 0) -> Proveedor:
    return Proveedor(
        id=fila["id"],
        nombre=fila["nombre"],
        telefono=fila["telefono"],
        contacto=fila["contacto"],
        correo=fila["correo"],
        descripcion=fila["descripcion"],
        productos=productos,
    )


def listar(conexion: sqlite3.Connection) -> list[Proveedor]:
    """Todos, por nombre, con cuántos productos activos trae cada uno."""
    filas = conexion.execute(
        f"SELECT {_CAMPOS}, COUNT(p.id) AS productos FROM proveedor v "
        "LEFT JOIN producto_proveedor pp ON pp.proveedor_id = v.id "
        "LEFT JOIN producto p ON p.id = pp.producto_id AND p.activo = 1 "
        "GROUP BY v.id ORDER BY v.nombre COLLATE NOCASE"
    ).fetchall()
    return [_desde_fila(f, f["productos"]) for f in filas]


def obtener(conexion: sqlite3.Connection, proveedor_id: int) -> Proveedor | None:
    fila = conexion.execute(
        f"SELECT {_CAMPOS} FROM proveedor v WHERE v.id = ?", (proveedor_id,)
    ).fetchone()
    return None if fila is None else _desde_fila(fila)


def crear(conexion: sqlite3.Connection, datos: Proveedor) -> Proveedor:
    """Raises: DatosInvalidos si ya hay uno con ese nombre, sin distinguir mayúsculas."""
    try:
        cursor = conexion.execute(
            "INSERT INTO proveedor (nombre, telefono, contacto, correo, descripcion) "
            "VALUES (?, ?, ?, ?, ?)",
            (datos.nombre, datos.telefono, datos.contacto, datos.correo, datos.descripcion),
        )
    except sqlite3.IntegrityError as exc:
        raise DatosInvalidos(f"Ya existe el proveedor «{datos.nombre}».") from exc
    return Proveedor(
        id=cursor.lastrowid,
        nombre=datos.nombre,
        telefono=datos.telefono,
        contacto=datos.contacto,
        correo=datos.correo,
        descripcion=datos.descripcion,
    )


def editar(conexion: sqlite3.Connection, proveedor_id: int, datos: Proveedor) -> None:
    try:
        conexion.execute(
            "UPDATE proveedor SET nombre = ?, telefono = ?, contacto = ?, correo = ?, "
            "descripcion = ? WHERE id = ?",
            (
                datos.nombre,
                datos.telefono,
                datos.contacto,
                datos.correo,
                datos.descripcion,
                proveedor_id,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise DatosInvalidos(f"Ya existe el proveedor «{datos.nombre}».") from exc


def eliminar(conexion: sqlite3.Connection, proveedor_id: int) -> None:
    """Sus vínculos se van con él (ON DELETE CASCADE); los productos quedan."""
    conexion.execute("DELETE FROM proveedor WHERE id = ?", (proveedor_id,))


def vinculos(conexion: sqlite3.Connection) -> list[tuple[int, int]]:
    """Todos los pares (producto, proveedor) de los productos activos."""
    filas = conexion.execute(
        "SELECT pp.producto_id, pp.proveedor_id FROM producto_proveedor pp "
        "JOIN producto p ON p.id = pp.producto_id WHERE p.activo = 1"
    ).fetchall()
    return [(f[0], f[1]) for f in filas]


def de_producto(conexion: sqlite3.Connection, producto_id: int) -> list[int]:
    filas = conexion.execute(
        "SELECT proveedor_id FROM producto_proveedor WHERE producto_id = ?", (producto_id,)
    ).fetchall()
    return [f[0] for f in filas]


def fijar_de_producto(
    conexion: sqlite3.Connection, producto_id: int, proveedor_ids: list[int]
) -> None:
    """Deja a ese producto con exactamente esos proveedores."""
    conexion.execute("DELETE FROM producto_proveedor WHERE producto_id = ?", (producto_id,))
    conexion.executemany(
        "INSERT INTO producto_proveedor (producto_id, proveedor_id) VALUES (?, ?)",
        [(producto_id, p) for p in dict.fromkeys(proveedor_ids)],
    )


def fijar_productos_de(
    conexion: sqlite3.Connection, proveedor_id: int, producto_ids: list[int]
) -> None:
    """Deja a ese proveedor con exactamente esos productos (fase 34). Solo toca los vínculos de
    los productos activos: los de un producto dado de baja se conservan por si vuelve."""
    conexion.execute(
        "DELETE FROM producto_proveedor WHERE proveedor_id = ? "
        "AND producto_id IN (SELECT id FROM producto WHERE activo = 1)",
        (proveedor_id,),
    )
    conexion.executemany(
        "INSERT OR IGNORE INTO producto_proveedor (producto_id, proveedor_id) VALUES (?, ?)",
        [(p, proveedor_id) for p in dict.fromkeys(producto_ids)],
    )


def vincular(conexion: sqlite3.Connection, producto_ids: list[int], proveedor_id: int) -> None:
    conexion.executemany(
        "INSERT OR IGNORE INTO producto_proveedor (producto_id, proveedor_id) VALUES (?, ?)",
        [(p, proveedor_id) for p in producto_ids],
    )


def desvincular(conexion: sqlite3.Connection, producto_ids: list[int], proveedor_id: int) -> None:
    conexion.executemany(
        "DELETE FROM producto_proveedor WHERE producto_id = ? AND proveedor_id = ?",
        [(p, proveedor_id) for p in producto_ids],
    )


def productos_existentes(conexion: sqlite3.Connection, producto_ids: list[int]) -> set[int]:
    if not producto_ids:
        return set()
    marcas = ",".join("?" * len(producto_ids))
    filas = conexion.execute(
        f"SELECT id FROM producto WHERE id IN ({marcas})", list(producto_ids)
    ).fetchall()
    return {f[0] for f in filas}
