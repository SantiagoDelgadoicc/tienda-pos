"""Acceso a datos de las categorías de productos (fase 32)."""

from __future__ import annotations

import sqlite3

from ..domain.errors import DatosInvalidos
from ..domain.models import Categoria


def listar(conexion: sqlite3.Connection) -> list[Categoria]:
    """Todas, por nombre, con cuántos productos activos tiene cada una."""
    filas = conexion.execute(
        "SELECT c.id, c.nombre, COUNT(p.id) AS productos FROM categoria c "
        "LEFT JOIN producto p ON p.categoria_id = c.id AND p.activo = 1 "
        "GROUP BY c.id ORDER BY c.nombre COLLATE NOCASE"
    ).fetchall()
    return [Categoria(id=f["id"], nombre=f["nombre"], productos=f["productos"]) for f in filas]


def obtener(conexion: sqlite3.Connection, categoria_id: int) -> Categoria | None:
    fila = conexion.execute(
        "SELECT id, nombre FROM categoria WHERE id = ?", (categoria_id,)
    ).fetchone()
    return Categoria(id=fila["id"], nombre=fila["nombre"]) if fila else None


def crear(conexion: sqlite3.Connection, nombre: str) -> Categoria:
    """Raises: DatosInvalidos si ya hay una con ese nombre, sin distinguir mayúsculas."""
    try:
        cursor = conexion.execute("INSERT INTO categoria (nombre) VALUES (?)", (nombre,))
    except sqlite3.IntegrityError as exc:
        raise DatosInvalidos(f"Ya existe la categoría «{nombre}».") from exc
    return Categoria(id=cursor.lastrowid, nombre=nombre)


def renombrar(conexion: sqlite3.Connection, categoria_id: int, nombre: str) -> None:
    try:
        conexion.execute("UPDATE categoria SET nombre = ? WHERE id = ?", (nombre, categoria_id))
    except sqlite3.IntegrityError as exc:
        raise DatosInvalidos(f"Ya existe la categoría «{nombre}».") from exc


def eliminar(conexion: sqlite3.Connection, categoria_id: int) -> None:
    """Sus productos quedan sin categoría: lo hace la base (ON DELETE SET NULL)."""
    conexion.execute("DELETE FROM categoria WHERE id = ?", (categoria_id,))
