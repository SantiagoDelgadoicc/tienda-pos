"""Fase 33 (D-045): los proveedores de cada producto.

Lo pidió el cliente el 2026-12-12 junto con el informe de reposición. Santiago lo dejó por decidir
y el 2026-12-13 lo decidió: una lista de proveedores, un proveedor trae varios productos y un
producto puede venir de varios proveedores. El informe sigue agrupado por categoría y lleva el
proveedor en una columna.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.domain.errors import DatosInvalidos
from tienda_pos.domain.models import Producto
from tienda_pos.repositories import productos as repo_productos
from tienda_pos.services import catalogo


def _producto(conexion, codigo, nombre, stock=3, activo=True) -> Producto:
    with transaccion(conexion):
        producto = repo_productos.crear(
            conexion, Producto(codigo_barras=codigo, nombre=nombre, precio_clp=1000, stock=stock)
        )
        if not activo:
            repo_productos.desactivar(conexion, producto.id)
    return producto


def _de(conexion, producto: Producto) -> set[int]:
    return {v for p, v in catalogo.vinculos_de_proveedores(conexion) if p == producto.id}


class TestProveedores:
    def test_crear_limpia_los_espacios_y_guarda_el_telefono(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "  Coca   Cola ", " +56 9 1234 ")
        assert (coca.nombre, coca.telefono) == ("Coca Cola", "+56 9 1234")
        (listado,) = catalogo.listar_proveedores(conexion)
        assert (listado.nombre, listado.telefono, listado.productos) == ("Coca Cola", "+56 9 1234", 0)

    def test_el_telefono_es_opcional(self, conexion, cajero) -> None:
        assert catalogo.crear_proveedor(conexion, cajero, "Ideal").telefono == ""

    @pytest.mark.parametrize("nombre", ["Coca Cola", "COCA COLA", " coca  cola "])
    def test_no_se_repite_sin_distinguir_mayusculas(self, conexion, cajero, nombre) -> None:
        catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        with pytest.raises(DatosInvalidos, match="Ya existe"):
            catalogo.crear_proveedor(conexion, cajero, nombre)

    @pytest.mark.parametrize(
        ("nombre", "telefono"), [("", ""), ("   ", ""), ("x" * 61, ""), ("Ideal", "1" * 31)]
    )
    def test_datos_que_no_sirven(self, conexion, cajero, nombre, telefono) -> None:
        with pytest.raises(DatosInvalidos):
            catalogo.crear_proveedor(conexion, cajero, nombre, telefono)

    def test_sin_sesion_no(self, conexion) -> None:
        with pytest.raises(DatosInvalidos, match="Inicie sesión"):
            catalogo.crear_proveedor(conexion, None, "Ideal")

    def test_ordenados_por_nombre(self, conexion, cajero) -> None:
        for nombre in ("ideal", "Coca Cola", "Agrosuper"):
            catalogo.crear_proveedor(conexion, cajero, nombre)
        assert [v.nombre for v in catalogo.listar_proveedores(conexion)] == [
            "Agrosuper", "Coca Cola", "ideal"
        ]

    def test_editar(self, conexion, cajero) -> None:
        ideal = catalogo.crear_proveedor(conexion, cajero, "Idel")
        catalogo.editar_proveedor(conexion, cajero, ideal.id, "Ideal", "222")
        (listado,) = catalogo.listar_proveedores(conexion)
        assert (listado.nombre, listado.telefono) == ("Ideal", "222")

    def test_editar_con_el_nombre_de_otro(self, conexion, cajero) -> None:
        catalogo.crear_proveedor(conexion, cajero, "Ideal")
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        with pytest.raises(DatosInvalidos, match="Ya existe"):
            catalogo.editar_proveedor(conexion, cajero, coca.id, "ideal")

    def test_editar_uno_que_no_existe(self, conexion, cajero) -> None:
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.editar_proveedor(conexion, cajero, 999, "Ideal")


class TestDeQuienVieneCadaProducto:
    def test_un_producto_de_varios_y_un_proveedor_de_varios(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        mayorista = catalogo.crear_proveedor(conexion, cajero, "Mayorista")
        cola = _producto(conexion, "1", "Cola")
        sprite = _producto(conexion, "2", "Sprite")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [coca.id, mayorista.id])
        catalogo.fijar_proveedores_de(conexion, cajero, sprite.id, [coca.id])
        assert _de(conexion, cola) == {coca.id, mayorista.id}
        assert _de(conexion, sprite) == {coca.id}
        cuantos = {v.nombre: v.productos for v in catalogo.listar_proveedores(conexion)}
        assert cuantos == {"Coca Cola": 2, "Mayorista": 1}

    def test_fijar_reemplaza_y_vacio_quita_todos(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        mayorista = catalogo.crear_proveedor(conexion, cajero, "Mayorista")
        cola = _producto(conexion, "1", "Cola")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [coca.id])
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [mayorista.id, mayorista.id])
        assert _de(conexion, cola) == {mayorista.id}
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [])
        assert _de(conexion, cola) == set()

    def test_fijar_con_un_proveedor_que_no_existe_no_cambia_nada(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [coca.id])
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [999])
        assert _de(conexion, cola) == {coca.id}

    @pytest.mark.parametrize("ids", [None, "1", [True], ["1"]])
    def test_fijar_con_ids_que_no_sirven(self, conexion, cajero, ids) -> None:
        cola = _producto(conexion, "1", "Cola")
        with pytest.raises(DatosInvalidos):
            catalogo.fijar_proveedores_de(conexion, cajero, cola.id, ids)

    def test_fijar_a_un_producto_que_no_existe(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.fijar_proveedores_de(conexion, cajero, 999, [coca.id])

    def test_agregar_a_varios_no_les_quita_los_que_tenian(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        mayorista = catalogo.crear_proveedor(conexion, cajero, "Mayorista")
        cola = _producto(conexion, "1", "Cola")
        sprite = _producto(conexion, "2", "Sprite")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [mayorista.id])
        catalogo.vincular_proveedor(conexion, cajero, [cola.id, sprite.id], coca.id)
        # Dos veces no duplica.
        catalogo.vincular_proveedor(conexion, cajero, [cola.id], coca.id)
        assert _de(conexion, cola) == {coca.id, mayorista.id}
        assert _de(conexion, sprite) == {coca.id}

    def test_quitar_de_varios_solo_quita_ese(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        mayorista = catalogo.crear_proveedor(conexion, cajero, "Mayorista")
        cola = _producto(conexion, "1", "Cola")
        sprite = _producto(conexion, "2", "Sprite")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [coca.id, mayorista.id])
        catalogo.vincular_proveedor(conexion, cajero, [cola.id, sprite.id], coca.id, quitar=True)
        assert _de(conexion, cola) == {mayorista.id}
        assert _de(conexion, sprite) == set()

    def test_vincular_sin_productos_o_sin_proveedor(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        with pytest.raises(DatosInvalidos, match="Seleccione"):
            catalogo.vincular_proveedor(conexion, cajero, [], coca.id)
        with pytest.raises(DatosInvalidos, match="Elija"):
            catalogo.vincular_proveedor(conexion, cajero, [cola.id], None)
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.vincular_proveedor(conexion, cajero, [cola.id, 999], coca.id)
        assert _de(conexion, cola) == set()

    def test_sin_sesion_no_se_cambia(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        with pytest.raises(DatosInvalidos, match="Inicie sesión"):
            catalogo.vincular_proveedor(conexion, None, [cola.id], coca.id)
        with pytest.raises(DatosInvalidos, match="Inicie sesión"):
            catalogo.fijar_proveedores_de(conexion, None, cola.id, [coca.id])

    def test_borrar_el_proveedor_no_borra_productos(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [coca.id])
        catalogo.eliminar_proveedor(conexion, cajero, coca.id)
        assert catalogo.listar_proveedores(conexion) == []
        assert catalogo.vinculos_de_proveedores(conexion) == []
        assert repo_productos.obtener_por_id(conexion, cola.id).activo

    def test_los_dados_de_baja_no_cuentan_ni_aparecen(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        vieja = _producto(conexion, "2", "Cola vieja")
        catalogo.vincular_proveedor(conexion, cajero, [cola.id, vieja.id], coca.id)
        with transaccion(conexion):
            repo_productos.desactivar(conexion, vieja.id)
        assert catalogo.listar_proveedores(conexion)[0].productos == 1
        assert catalogo.vinculos_de_proveedores(conexion) == [(cola.id, coca.id)]

    def test_editar_el_producto_no_le_borra_los_proveedores(self, conexion, cajero) -> None:
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [coca.id])
        catalogo.actualizar_producto(conexion, cajero, cola.id, "1", "Cola 2L", 1500, 4)
        assert _de(conexion, cola) == {coca.id}


class TestMigracion:
    def test_una_base_de_la_version_9_pasa_a_la_10_sin_tocar_lo_que_habia(self) -> None:
        from tienda_pos.db.migrations import _MIGRACIONES, VERSION_ESQUEMA, aplicar_migraciones

        antigua = sqlite3.connect(":memory:")
        antigua.row_factory = sqlite3.Row
        antigua.execute("PRAGMA foreign_keys = ON")
        for version in range(1, 10):
            _MIGRACIONES[version](antigua)
        antigua.execute("PRAGMA user_version = 9")
        antigua.execute("INSERT INTO categoria (nombre) VALUES ('Bebidas')")
        antigua.execute(
            "INSERT INTO producto (codigo_barras, nombre, precio_clp, stock, categoria_id, stock_minimo) "
            "VALUES ('7801', 'Cola', 1500, 3, 1, 2)"
        )
        antigua.commit()

        assert aplicar_migraciones(antigua) == VERSION_ESQUEMA == 10
        producto = repo_productos.obtener_por_codigo(antigua, "7801")
        assert (producto.nombre, producto.categoria_id, producto.stock_minimo) == ("Cola", 1, 2)
        assert antigua.execute("SELECT COUNT(*) FROM proveedor").fetchone()[0] == 0
        assert antigua.execute("SELECT COUNT(*) FROM producto_proveedor").fetchone()[0] == 0


class TestPorLaRed:
    def test_la_caja_2_administra_proveedores(self) -> None:
        from tienda_pos.db.inicio import abrir_base_datos
        from tienda_pos.domain.models import Rol
        from tienda_pos.red.cliente import SesionRemota
        from tienda_pos.red.servidor import ServidorTienda
        from tienda_pos.red.sesion import SesionLocal
        from tienda_pos.services import auth

        from .test_red import _puerto_libre

        conexion = abrir_base_datos(":memory:", con_datos_demo=False, compartida_entre_hilos=True)
        try:
            with transaccion(conexion):
                ana = auth.crear_usuario(conexion, "Ana", Rol.CAJERO, "1234")
            cola = _producto(conexion, "1", "Cola")
            sprite = _producto(conexion, "2", "Sprite")
            local = SesionLocal(conexion)
            puerto = _puerto_libre()
            with ServidorTienda(local, host="127.0.0.1", puerto=puerto):
                remota = SesionRemota("127.0.0.1", puerto)
                coca = remota.crear_proveedor(ana, "Coca Cola", "222")
                mayorista = remota.crear_proveedor(ana, "Mayorista")
                remota.editar_proveedor(ana, mayorista.id, "Mayorista 10", "333")
                remota.fijar_proveedores_de(ana, cola.id, [coca.id, mayorista.id])
                remota.vincular_proveedor(ana, [sprite.id], coca.id)
                assert sorted(remota.vinculos_de_proveedores()) == sorted(
                    [(cola.id, coca.id), (cola.id, mayorista.id), (sprite.id, coca.id)]
                )
                remota.vincular_proveedor(ana, [cola.id, sprite.id], coca.id, quitar=True)
                assert remota.vinculos_de_proveedores() == [(cola.id, mayorista.id)]
                assert [(v.nombre, v.telefono, v.productos) for v in remota.listar_proveedores()] == [
                    ("Coca Cola", "222", 0),
                    ("Mayorista 10", "333", 1),
                ]
                with pytest.raises(DatosInvalidos, match="Ya existe"):
                    remota.crear_proveedor(ana, "coca cola")
                remota.eliminar_proveedor(ana, coca.id)
                assert [v.nombre for v in remota.listar_proveedores()] == ["Mayorista 10"]
        finally:
            conexion.close()


# ------------------------------------------------------------------------------- el PDF

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestPdf:
    @pytest.fixture(autouse=True)
    def _qt(self, app):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")

    def test_el_proveedor_va_en_una_columna(self, tmp_path) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        productos = [
            Producto(id=1, codigo_barras="1", nombre="Cola", precio_clp=1, stock=2, categoria_id=1),
            Producto(id=2, codigo_barras="2", nombre="Bolsas", precio_clp=1, stock=0),
        ]
        proveedores = {1: ["Coca Cola", "Mayorista & Cía"], 2: []}
        html = inf.html_del_informe(productos, {1: "Bebidas"}, 5, datetime(2026, 12, 13), proveedores)
        assert ">Proveedor<" in html
        assert "Coca Cola, Mayorista &amp; Cía" in html
        # Sigue agrupado por categoría.
        assert html.index("Bebidas") < html.index("Cola") < html.index("Sin categoría")
        ruta = inf.generar_pdf(productos, {1: "Bebidas"}, 5, tmp_path, proveedores=proveedores)
        assert ruta.read_bytes().startswith(b"%PDF")


# ------------------------------------------------------------------------------- pantalla


class TestPantalla:
    @pytest.fixture
    def vista(self, como_admin, conexion):
        como_admin.mostrar_productos()
        return como_admin.vista_productos

    def _fila_de(self, vista, nombre) -> int:
        return next(f for f in range(vista.tabla.rowCount()) if vista.tabla.item(f, 1).text() == nombre)

    def test_la_columna_y_el_filtro_por_proveedor(self, vista, conexion) -> None:
        from tienda_pos.ui.productos_view import COL_PROVEEDORES

        coca = catalogo.crear_proveedor(conexion, vista.usuario, "Coca Cola")
        mayorista = catalogo.crear_proveedor(conexion, vista.usuario, "Mayorista")
        primero = vista._productos[0]
        catalogo.fijar_proveedores_de(conexion, vista.usuario, primero.id, [mayorista.id, coca.id])
        vista.recargar()
        fila = self._fila_de(vista, primero.nombre)
        assert vista.tabla.item(fila, COL_PROVEEDORES).text() == "Coca Cola, Mayorista"
        vista.campo_filtro.setText("mayoris")
        assert vista.tabla.rowCount() == 1

    def test_agregar_un_proveedor_a_los_marcados(self, vista, conexion, monkeypatch) -> None:
        from PySide6.QtWidgets import QAbstractItemView

        from tienda_pos.ui import productos_view as pv
        from tienda_pos.ui.proveedores_dialogo import DialogoProveedores

        coca = catalogo.crear_proveedor(conexion, vista.usuario, "Coca Cola")
        vista.recargar()
        vista.tabla.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        vista.tabla.selectRow(0)
        vista.tabla.selectRow(1)
        marcados = vista._seleccionados()
        assert len(marcados) == 2

        real = DialogoProveedores

        def ventana(sesion, usuario, elegidos, padre):
            dialogo = real(sesion, usuario, elegidos, padre)
            assert "2 productos marcados" in dialogo.rotulo_marcados.text()
            assert dialogo.elegido().id == coca.id
            dialogo.boton_agregar.click()
            assert "quedó como proveedor de 2 productos" in dialogo.aviso.text()
            dialogo.exec = lambda: 0
            return dialogo

        monkeypatch.setattr(pv, "DialogoProveedores", ventana)
        vista.administrar_proveedores()
        assert {p for p, _ in catalogo.vinculos_de_proveedores(conexion)} == {m.id for m in marcados}
        assert all(
            vista._texto_proveedores(m) == "Coca Cola" for m in marcados
        )

    def test_sin_marcados_no_ofrece_agregar(self, vista, app) -> None:
        from tienda_pos.ui.proveedores_dialogo import DialogoProveedores

        dialogo = DialogoProveedores(vista._sesion, vista.usuario, [], vista)
        assert dialogo.boton_agregar.isHidden() and dialogo.boton_quitar.isHidden()
        dialogo.deleteLater()

    def test_crear_y_borrar_desde_la_ventana(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import dialogos, proveedores_dialogo as pd

        class Falso:
            def __init__(self, *_a, **_k) -> None:
                self.nombre, self.telefono = "Ideal", "222"

            def exec(self) -> bool:
                return True

        monkeypatch.setattr(pd, "DialogoDatosProveedor", Falso)
        monkeypatch.setattr(dialogos, "confirmar", lambda *a, **k: True)
        dialogo = pd.DialogoProveedores(vista._sesion, vista.usuario, [], vista)
        dialogo.crear()
        assert [(v.nombre, v.telefono) for v in catalogo.listar_proveedores(conexion)] == [("Ideal", "222")]
        assert dialogo.tabla.rowCount() == 1 and dialogo.hubo_cambios
        dialogo.borrar()
        assert catalogo.listar_proveedores(conexion) == []
        dialogo.deleteLater()

    def test_el_formulario_marca_proveedores_y_crea_uno_nuevo(self, vista, conexion, monkeypatch) -> None:
        from PySide6.QtCore import Qt

        from tienda_pos.ui import productos_view as pv

        coca = catalogo.crear_proveedor(conexion, vista.usuario, "Coca Cola")
        vista.recargar()
        real_elegir = pv.DialogoElegirProveedores

        def elegir(proveedores, elegidos, crear, padre):
            dialogo = real_elegir(proveedores, elegidos, crear, padre)
            dialogo.lista.item(0).setCheckState(Qt.CheckState.Checked)
            dialogo.campo_filtro.setText("Mayorista")
            assert dialogo.boton_nuevo.isVisibleTo(dialogo)
            dialogo._crear_desde_filtro()
            dialogo.exec = lambda: True
            return dialogo

        real = pv.DialogoProducto

        def formulario(padre, producto, **kwargs):
            dialogo = real(padre, producto, **kwargs)
            assert dialogo.texto_proveedores.text() == "Ninguno"
            dialogo._elegir_proveedores()
            assert dialogo.texto_proveedores.text() == "Coca Cola, Mayorista"
            dialogo.exec = lambda: True
            return dialogo

        monkeypatch.setattr(pv, "DialogoElegirProveedores", elegir)
        monkeypatch.setattr(pv, "DialogoProducto", formulario)
        vista.tabla.selectRow(0)
        elegido = vista._seleccionado()
        vista.editar()
        mayorista = next(v for v in catalogo.listar_proveedores(conexion) if v.nombre == "Mayorista")
        assert _de(conexion, elegido) == {coca.id, mayorista.id}

    def test_el_formulario_sin_cambios_no_toca_los_proveedores(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import productos_view as pv

        coca = catalogo.crear_proveedor(conexion, vista.usuario, "Coca Cola")
        primero = vista._productos[0]
        catalogo.fijar_proveedores_de(conexion, vista.usuario, primero.id, [coca.id])
        vista.recargar()
        llamadas: list = []
        monkeypatch.setattr(vista._sesion, "fijar_proveedores_de", lambda *a: llamadas.append(a))
        real = pv.DialogoProducto

        def formulario(padre, producto, **kwargs):
            dialogo = real(padre, producto, **kwargs)
            assert dialogo.texto_proveedores.text() == "Coca Cola"
            assert dialogo.proveedor_ids is None
            dialogo.exec = lambda: True
            return dialogo

        monkeypatch.setattr(pv, "DialogoProducto", formulario)
        vista.tabla.selectRow(self._fila_de(vista, primero.nombre))
        vista.editar()
        assert llamadas == []
