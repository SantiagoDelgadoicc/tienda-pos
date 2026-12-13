"""Acceso a datos de los proveedores y de qué productos trae cada uno (fase 33)."""

from __future__ import annotations

import sqlite3

from ..domain.errors import DatosInvalidos
from ..domain.models import Proveedor


def listar(conexion: sqlite3.Connection) -> list[Proveedor]:
    """Todos, por nombre, con cuántos productos activos trae cada uno."""
    filas = conexion.execute(
        "SELECT v.id, v.nombre, v.telefono, COUNT(p.id) AS productos FROM proveedor v "
        "LEFT JOIN producto_proveedor pp ON pp.proveedor_id = v.id "
        "LEFT JOIN producto p ON p.id = pp.producto_id AND p.activo = 1 "
        "GROUP BY v.id ORDER BY v.nombre COLLATE NOCASE"
    ).fetchall()
    return [
        Proveedor(id=f["id"], nombre=f["nombre"], telefono=f["telefono"], productos=f["productos"])
        for f in filas
    ]


def obtener(conexion: sqlite3.Connection, proveedor_id: int) -> Proveedor | None:
    fila = conexion.execute(
        "SELECT id, nombre, telefono FROM proveedor WHERE id = ?", (proveedor_id,)
    ).fetchone()
    if fila is None:
        return None
    return Proveedor(id=fila["id"], nombre=fila["nombre"], telefono=fila["telefono"])


def crear(conexion: sqlite3.Connection, nombre: str, telefono: str) -> Proveedor:
    """Raises: DatosInvalidos si ya hay uno con ese nombre, sin distinguir mayúsculas."""
    try:
        cursor = conexion.execute(
            "INSERT INTO proveedor (nombre, telefono) VALUES (?, ?)", (nombre, telefono)
        )
    except sqlite3.IntegrityError as exc:
        raise DatosInvalidos(f"Ya existe el proveedor «{nombre}».") from exc
    return Proveedor(id=cursor.lastrowid, nombre=nombre, telefono=telefono)


def editar(conexion: sqlite3.Connection, proveedor_id: int, nombre: str, telefono: str) -> None:
    try:
        conexion.execute(
            "UPDATE proveedor SET nombre = ?, telefono = ? WHERE id = ?",
            (nombre, telefono, proveedor_id),
        )
    except sqlite3.IntegrityError as exc:
        raise DatosInvalidos(f"Ya existe el proveedor «{nombre}».") from exc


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
