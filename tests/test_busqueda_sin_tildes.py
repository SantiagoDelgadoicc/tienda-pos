"""Buscar por nombre sin fijarse en tildes ni mayúsculas (revisión antes de instalar, 2026-12-14).

`LIKE ... COLLATE NOCASE` de SQLite solo iguala mayúsculas en letras sin tilde: "jamon" no
encontraba "Jamón" y "ñandú" no encontraba "ÑANDÚ". Se encontró con la prueba de punta a punta
sobre una copia de la base de la tienda.
"""

from __future__ import annotations

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.db.inicio import abrir_base_datos
from tienda_pos.domain.models import Producto
from tienda_pos.repositories import productos as repo
from tienda_pos.services import catalogo
from tienda_pos.utils.texto import patron_like, sin_tildes


@pytest.fixture
def conexion():
    con = abrir_base_datos(":memory:", con_datos_demo=False)
    with transaccion(con):
        for i, nombre in enumerate(
            ["Jamón pierna", "ÑOQUIS CAROZZI", "Café 50% más", "Pan_batido", "Azúcar IANSA"]
        ):
            repo.crear(con, Producto(codigo_barras=f"78000{i}", nombre=nombre, precio_clp=100, stock=1))
    yield con
    con.close()


def _nombres(con, texto: str) -> list[str]:
    return [p.nombre for p in catalogo.buscar_por_nombre(con, texto)]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("jamon", ["Jamón pierna"]),
        ("JAMÓN", ["Jamón pierna"]),
        ("ñoquis", ["ÑOQUIS CAROZZI"]),
        ("noquis", ["ÑOQUIS CAROZZI"]),
        ("azucar", ["Azúcar IANSA"]),
        ("  jamón   pierna ", ["Jamón pierna"]),
    ],
)
def test_sin_tildes_ni_mayusculas(conexion, texto, esperado) -> None:
    assert _nombres(conexion, texto) == esperado


def test_porcentaje_y_guion_bajo_se_buscan_tal_cual(conexion) -> None:
    assert _nombres(conexion, "50%") == ["Café 50% más"]
    assert _nombres(conexion, "0%") == ["Café 50% más"]
    assert _nombres(conexion, "n_") == ["Pan_batido"]
    assert _nombres(conexion, "n_b") == ["Pan_batido"]
    assert _nombres(conexion, "a_u") == []  # el _ ya no es "cualquier letra"


def test_los_dados_de_baja_no_salen(conexion) -> None:
    jamon = catalogo.buscar_por_nombre(conexion, "jamon")[0]
    with transaccion(conexion):
        conexion.execute("UPDATE producto SET activo = 0 WHERE id = ?", (jamon.id,))
    assert _nombres(conexion, "jamon") == []


def test_las_funciones() -> None:
    assert sin_tildes("Jamón ÑANDÚ") == "jamon nandu"
    assert sin_tildes(None) == ""
    assert patron_like(" 50%  de\\x ") == "%50\\% de\\\\x%"
