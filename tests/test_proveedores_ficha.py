"""Fase 34: la pantalla Proveedores, su ficha de contacto y el informe más formal.

Lo pidió el cliente el 2026-12-14: "un apartado de proveedores donde llenar la info de contacto,
que eso se refleje en el informe, y de ahí asignar qué productos provee cada proveedor", y que el
documento fuera "un poco más profesional".
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.domain.errors import DatosInvalidos
from tienda_pos.domain.models import Producto, Proveedor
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


def _productos_de(conexion: sqlite3.Connection, proveedor: Proveedor) -> set[int]:
    filas = conexion.execute(
        "SELECT producto_id FROM producto_proveedor WHERE proveedor_id = ?", (proveedor.id,)
    ).fetchall()
    return {f[0] for f in filas}


class TestFicha:
    def test_guarda_los_datos_de_contacto(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(
            conexion, cajero, "CCU", " +56 9 1234 ", "  Marcela   Rojas ", " pedidos@ccu.cl ",
            "  Bebidas  y cervezas. \n\n\n\n Pasa los martes. ",
        )
        assert (ccu.contacto, ccu.correo) == ("Marcela Rojas", "pedidos@ccu.cl")
        assert ccu.descripcion == "Bebidas y cervezas.\n\nPasa los martes."
        (listado,) = catalogo.listar_proveedores(conexion)
        assert (listado.telefono, listado.contacto, listado.correo, listado.descripcion) == (
            "+56 9 1234", "Marcela Rojas", "pedidos@ccu.cl", "Bebidas y cervezas.\n\nPasa los martes."
        )

    def test_todo_es_opcional_menos_el_nombre(self, conexion, cajero) -> None:
        ideal = catalogo.crear_proveedor(conexion, cajero, "Ideal")
        assert (ideal.telefono, ideal.contacto, ideal.correo, ideal.descripcion) == ("", "", "", "")

    @pytest.mark.parametrize("correo", ["pedidos", "pedidos@ccu", "a b@ccu.cl", "@ccu.cl"])
    def test_un_correo_que_no_lo_parece(self, conexion, cajero, correo) -> None:
        with pytest.raises(DatosInvalidos, match="correo"):
            catalogo.crear_proveedor(conexion, cajero, "CCU", correo=correo)
        assert catalogo.listar_proveedores(conexion) == []

    @pytest.mark.parametrize(
        "campos",
        [
            {"contacto": "x" * 61},
            {"correo": "a@b.cl" + "x" * 80},
            {"descripcion": "x" * 301},
        ],
    )
    def test_largos_maximos(self, conexion, cajero, campos) -> None:
        with pytest.raises(DatosInvalidos, match="no puede pasar"):
            catalogo.crear_proveedor(conexion, cajero, "CCU", **campos)

    def test_editar_cambia_la_ficha_entera(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU", "1", "Marcela", "a@b.cl", "Martes")
        catalogo.editar_proveedor(conexion, cajero, ccu.id, "CCU Chile", "2", "Jorge")
        (listado,) = catalogo.listar_proveedores(conexion)
        assert (listado.nombre, listado.telefono, listado.contacto, listado.correo, listado.descripcion) == (
            "CCU Chile", "2", "Jorge", "", ""
        )

    def test_editar_con_un_correo_malo_no_cambia_nada(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU", correo="a@b.cl")
        with pytest.raises(DatosInvalidos):
            catalogo.editar_proveedor(conexion, cajero, ccu.id, "Otro", correo="malo")
        (listado,) = catalogo.listar_proveedores(conexion)
        assert (listado.nombre, listado.correo) == ("CCU", "a@b.cl")


class TestProductosDeUnProveedor:
    def test_fija_exactamente_esos(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU")
        cola, agua, pan = (_producto(conexion, str(i), n) for i, n in enumerate(("Cola", "Agua", "Pan")))
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [cola.id, agua.id, cola.id])
        assert _productos_de(conexion, ccu) == {cola.id, agua.id}
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [pan.id])
        assert _productos_de(conexion, ccu) == {pan.id}
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [])
        assert _productos_de(conexion, ccu) == set()

    def test_no_toca_los_otros_proveedores_del_producto(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU")
        coca = catalogo.crear_proveedor(conexion, cajero, "Coca Cola")
        cola = _producto(conexion, "1", "Cola")
        catalogo.fijar_proveedores_de(conexion, cajero, cola.id, [ccu.id, coca.id])
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [])
        assert _productos_de(conexion, coca) == {cola.id}

    def test_conserva_los_de_un_producto_dado_de_baja(self, conexion, cajero) -> None:
        """La lista de la pantalla solo tiene los activos: guardar no debe borrar lo de un
        producto dado de baja, que vuelve con sus proveedores si se reactiva."""
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU")
        viejo = _producto(conexion, "1", "Viejo")
        cola = _producto(conexion, "2", "Cola")
        catalogo.fijar_proveedores_de(conexion, cajero, viejo.id, [ccu.id])
        with transaccion(conexion):
            repo_productos.desactivar(conexion, viejo.id)
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [cola.id])
        assert _productos_de(conexion, ccu) == {viejo.id, cola.id}

    def test_un_producto_que_no_existe_no_cambia_nada(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU")
        cola = _producto(conexion, "1", "Cola")
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [cola.id])
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [cola.id, 999])
        assert _productos_de(conexion, ccu) == {cola.id}

    @pytest.mark.parametrize("ids", [None, "1", [1.5], [True], ["1"]])
    def test_ids_que_no_sirven(self, conexion, cajero, ids) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU")
        with pytest.raises(DatosInvalidos):
            catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, ids)

    def test_un_proveedor_que_no_existe(self, conexion, cajero) -> None:
        cola = _producto(conexion, "1", "Cola")
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.fijar_productos_de_proveedor(conexion, cajero, 999, [cola.id])

    def test_sin_sesion_no(self, conexion, cajero) -> None:
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU")
        with pytest.raises(DatosInvalidos, match="Inicie sesión"):
            catalogo.fijar_productos_de_proveedor(conexion, None, ccu.id, [])


class TestMigracion:
    def test_la_10_trae_la_ficha_de_contacto(self) -> None:
        from tienda_pos.db.migrations import _MIGRACIONES, aplicar_migraciones

        antigua = sqlite3.connect(":memory:")
        antigua.row_factory = sqlite3.Row
        antigua.execute("PRAGMA foreign_keys = ON")
        for version in range(1, 10):
            _MIGRACIONES[version](antigua)
        antigua.execute("PRAGMA user_version = 9")
        antigua.commit()
        aplicar_migraciones(antigua)
        columnas = {f[1] for f in antigua.execute("PRAGMA table_info(proveedor)")}
        assert {"telefono", "contacto", "correo", "descripcion"} <= columnas


class TestPorLaRed:
    def test_la_caja_2_llena_la_ficha_y_marca_los_productos(self) -> None:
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
            agua = _producto(conexion, "2", "Agua")
            puerto = _puerto_libre()
            with ServidorTienda(SesionLocal(conexion), host="127.0.0.1", puerto=puerto):
                remota = SesionRemota("127.0.0.1", puerto)
                ccu = remota.crear_proveedor(ana, "CCU", "222", "Marcela", "a@b.cl", "Martes\nContado")
                assert (ccu.contacto, ccu.correo, ccu.descripcion) == ("Marcela", "a@b.cl", "Martes\nContado")
                remota.editar_proveedor(ana, ccu.id, "CCU", "333", "Jorge", "", "Jueves")
                remota.fijar_productos_de_proveedor(ana, ccu.id, [cola.id, agua.id])
                (listado,) = remota.listar_proveedores()
                assert (listado.telefono, listado.contacto, listado.correo, listado.descripcion, listado.productos) == (
                    "333", "Jorge", "", "Jueves", 2
                )
                with pytest.raises(DatosInvalidos, match="correo"):
                    remota.editar_proveedor(ana, ccu.id, "CCU", correo="malo")
                remota.fijar_productos_de_proveedor(ana, ccu.id, [])
                assert remota.vinculos_de_proveedores() == []
        finally:
            conexion.close()


# ------------------------------------------------------------------------------- el PDF

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestInforme:
    @pytest.fixture(autouse=True)
    def _qt(self, app):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")

    @staticmethod
    def _datos():
        productos = [
            Producto(id=1, codigo_barras="1", nombre="Cola", precio_clp=1, stock=2, categoria_id=1),
            Producto(id=2, codigo_barras="2", nombre="Agua", precio_clp=1, stock=0, categoria_id=1),
            Producto(id=3, codigo_barras="3", nombre="Bolsas", precio_clp=1, stock=1),
        ]
        proveedores = {1: ["CCU & Cía"], 2: ["CCU & Cía", "Ideal"]}
        fichas = [
            Proveedor(id=1, nombre="CCU & Cía", telefono="+56 9 1", contacto="Marcela",
                      correo="a@b.cl", descripcion="Martes\n<contado>"),
            Proveedor(id=2, nombre="Ideal"),
            Proveedor(id=3, nombre="Nadie", telefono="999"),
        ]
        return productos, proveedores, fichas

    def test_la_seccion_de_contactos(self) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        productos, proveedores, fichas = self._datos()
        html = inf.html_del_informe(
            productos, {1: "Bebidas"}, 5, datetime(2026, 12, 14, 10, 5), proveedores, fichas, "Ana"
        )
        assert "Contacto de proveedores" in html
        contactos = html[html.index("Contacto de proveedores"):]
        assert "CCU &amp; Cía" in contactos and "Marcela" in contactos and "a@b.cl" in contactos
        assert "Martes<br>&lt;contado&gt;" in contactos
        # Solo los proveedores de lo que hay que reponer, con cuántos productos suyos.
        assert "Ideal" in contactos and "Nadie" not in contactos and "999" not in contactos
        assert ">2</td>" in contactos and ">1</td>" in contactos
        assert "1 producto no tiene proveedor asignado" in contactos

    def test_la_cabecera_y_el_resumen(self) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        productos, proveedores, fichas = self._datos()
        html = inf.html_del_informe(
            productos, {1: "Bebidas"}, 5, datetime(2026, 12, 14, 10, 5), proveedores, fichas, "Ana"
        )
        assert "Informe de reposición" in html and "Fecha: 14 de diciembre de 2026, 10:05" in html
        assert "Preparado por: Ana" in html and "Botillería y market" in html
        assert "Productos por reponer: <b>3</b>" in html and "Sin stock: <b>1</b>" in html
        assert "Sin proveedor: <b>1</b>" in html
        assert ">Sin proveedor</td>" in html  # en la fila de Bolsas
        # Sobrio, como una factura (Santiago, 2026-12-14): sin logotipo ni colores.
        assert "<img" not in html and "bgcolor" not in html
        assert "Bebidas (2)" in html and "Sin categoría (1)" in html

    def test_sin_fichas_ni_vinculos_no_hay_seccion_vacia(self) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        productos, proveedores, fichas = self._datos()
        html = inf.html_del_informe(productos[:2], {1: "Bebidas"}, 5, datetime(2026, 12, 14), proveedores, [])
        assert "Contacto de proveedores" not in html

    def test_la_fecha_larga(self) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        assert inf.fecha_larga(datetime(2027, 1, 3, 8, 7)) == "3 de enero de 2027, 08:07"

    def test_un_informe_largo_tiene_varias_paginas_con_su_pie(self, tmp_path) -> None:
        from PySide6.QtPdf import QPdfDocument

        from tienda_pos.ui import informe_reposicion as inf

        productos = [
            Producto(id=i, codigo_barras=str(7800000000000 + i), nombre=f"Producto {i}",
                     precio_clp=1, stock=i % 3, categoria_id=1 + i % 3)
            for i in range(1, 121)
        ]
        _, _, fichas = self._datos()
        ruta = inf.generar_pdf(
            productos, {1: "Abarrotes", 2: "Licorería", 3: "Confitería"}, 5, tmp_path,
            datetime(2026, 12, 14, 10, 5), {1: ["Ideal"]}, fichas, "Ana",
        )
        documento = QPdfDocument()
        documento.load(str(ruta))
        paginas = documento.pageCount()
        assert paginas >= 3
        ultima = documento.getAllText(paginas - 1).text()
        # Sin pantalla (QT_QPA_PLATFORM=offscreen) Qt no tiene fuentes y el PDF sale sin texto
        # que leer; con pantalla, el pie y la sección de contactos se comprueban de verdad.
        if ultima:
            assert f"Página {paginas} de {paginas}" in ultima
            assert "Contacto de proveedores" in ultima


# ------------------------------------------------------------------------------- pantalla


class TestPantalla:
    @pytest.fixture
    def vista(self, ventana):
        ventana.mostrar_proveedores()
        return ventana.vista_proveedores

    def test_esta_en_la_barra_y_entra_un_cajero_sin_pin(self, ventana) -> None:
        assert "proveedores" in ventana.barra_lateral._botones
        ventana._navegar("proveedores")
        assert ventana.pantallas.currentWidget() is ventana.vista_proveedores
        assert ventana.titulo_pantalla.text() == "Proveedores"
        assert ventana.subtitulo_pantalla.text() == "0 proveedores"

    def test_la_ficha_muestra_los_datos_y_los_productos(self, ventana, conexion) -> None:
        cajero = ventana.vista_proveedores.usuario or ventana.usuario
        ccu = catalogo.crear_proveedor(conexion, cajero, "CCU", "+56 9 1", "Marcela", "a@b.cl", "Martes")
        catalogo.crear_proveedor(conexion, cajero, "Ideal")
        productos = catalogo.listar(conexion)
        catalogo.fijar_productos_de_proveedor(conexion, cajero, ccu.id, [p.id for p in productos[:3]])
        ventana.mostrar_proveedores()
        vista = ventana.vista_proveedores
        assert vista.tabla.rowCount() == 2 and vista.elegido().nombre == "CCU"
        assert vista.titulo_ficha.text() == "CCU"
        assert vista._datos["contacto"].text() == "Marcela" and vista._datos["correo"].text() == "a@b.cl"
        assert vista.descripcion.text() == "Martes"
        assert vista.titulo_productos.text() == "Trae 3 productos"
        assert vista.lista_productos.count() == 3
        vista.tabla.selectRow(1)
        assert vista._datos["telefono"].text() == "Sin anotar"
        assert vista.sin_productos.isVisibleTo(vista) and not vista.lista_productos.isVisibleTo(vista)

    def test_el_buscador_filtra_por_nombre_o_contacto(self, ventana, conexion) -> None:
        usuario = ventana.usuario
        catalogo.crear_proveedor(conexion, usuario, "CCU", contacto="Marcela")
        catalogo.crear_proveedor(conexion, usuario, "Ideal", contacto="Jorge")
        ventana.mostrar_proveedores()
        vista = ventana.vista_proveedores
        vista.campo_filtro.setText("jor")
        assert vista.tabla.rowCount() == 1 and vista.elegido().nombre == "Ideal"
        vista.campo_filtro.setText("nadie")
        assert vista.tabla.rowCount() == 0 and vista.ninguno.isVisibleTo(vista)

    def test_crear_editar_y_borrar(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import proveedores_view as pv

        class Falso:
            ficha = ("CCU", "222", "Marcela", "a@b.cl", "Martes")

            def __init__(self, *_a, **_k) -> None:
                pass

            def exec(self) -> bool:
                return True

        monkeypatch.setattr(pv, "DialogoDatosProveedor", Falso)
        vista.crear()
        (ccu,) = catalogo.listar_proveedores(conexion)
        assert (ccu.nombre, ccu.contacto, ccu.descripcion) == ("CCU", "Marcela", "Martes")
        assert vista.elegido().id == ccu.id
        Falso.ficha = ("CCU Chile", "", "Jorge", "", "")
        vista.editar()
        (ccu,) = catalogo.listar_proveedores(conexion)
        assert (ccu.nombre, ccu.telefono, ccu.contacto) == ("CCU Chile", "", "Jorge")
        assert vista.titulo_ficha.text() == "CCU Chile"
        vista.borrar()
        assert catalogo.listar_proveedores(conexion) == []
        assert vista.vacio.isVisibleTo(vista)

    def test_un_correo_malo_avisa_y_no_guarda(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import dialogos
        from tienda_pos.ui import proveedores_view as pv

        class Falso:
            ficha = ("CCU", "", "", "malo", "")

            def __init__(self, *_a, **_k) -> None:
                pass

            def exec(self) -> bool:
                return True

        errores: list[str] = []
        monkeypatch.setattr(pv, "DialogoDatosProveedor", Falso)
        monkeypatch.setattr(dialogos, "mostrar_error", lambda _p, texto, *a, **k: errores.append(texto))
        vista.crear()
        assert errores and "correo" in errores[0]
        assert catalogo.listar_proveedores(conexion) == []

    def test_elegir_los_productos(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import proveedores_view as pv

        ccu = catalogo.crear_proveedor(conexion, vista.usuario, "CCU")
        productos = catalogo.listar(conexion)
        vista.recargar()
        recibido: dict = {}

        class Falso:
            def __init__(self, proveedor, todos, elegidos, padre=None) -> None:
                recibido.update(proveedor=proveedor.nombre, todos=len(todos), elegidos=list(elegidos))
                self.elegidos = [productos[0].id, productos[1].id]
                self.hubo_cambios = True

            def exec(self) -> bool:
                return True

        monkeypatch.setattr(pv, "DialogoProductosDeProveedor", Falso)
        vista.elegir_productos()
        assert recibido == {"proveedor": "CCU", "todos": len(productos), "elegidos": []}
        assert _productos_de(conexion, ccu) == {productos[0].id, productos[1].id}
        assert vista.titulo_productos.text() == "Trae 2 productos"
        assert vista.tabla.item(0, 3).text() == "2"


class TestDialogos:
    @pytest.fixture(autouse=True)
    def _qt(self, app):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")

    def test_la_ficha_del_dialogo(self) -> None:
        from tienda_pos.ui.proveedores_dialogo import DialogoDatosProveedor

        dialogo = DialogoDatosProveedor(
            None, Proveedor(id=1, nombre="CCU", telefono="1", contacto="Ana", correo="a@b.cl", descripcion="x\ny")
        )
        assert dialogo.ficha == ("CCU", "1", "Ana", "a@b.cl", "x\ny")
        dialogo.campo_contacto.setText("  Marcela   Rojas ")
        dialogo.campo_descripcion.setPlainText("  martes \n")
        assert dialogo.ficha == ("CCU", "1", "Marcela Rojas", "a@b.cl", "martes")
        dialogo.campo_descripcion.setPlainText("x" * 301)
        dialogo._validar()
        assert "301" in dialogo.error.text() and not dialogo.result()
        dialogo.deleteLater()

    def test_marcar_productos(self) -> None:
        from PySide6.QtCore import Qt

        from tienda_pos.ui.proveedores_dialogo import DialogoProductosDeProveedor

        productos = [
            Producto(id=1, codigo_barras="111", nombre="Agua", precio_clp=1, stock=1),
            Producto(id=2, codigo_barras="222", nombre="Cola", precio_clp=1, stock=1),
            Producto(id=3, codigo_barras="333", nombre="Bolsas", precio_clp=1, stock=1, activo=False),
            Producto(id=4, codigo_barras="444", nombre="Zapallo", precio_clp=1, stock=1),
        ]
        dialogo = DialogoProductosDeProveedor(Proveedor(id=1, nombre="CCU"), productos, [4])
        # Los que ya trae, primero; los dados de baja no salen.
        assert [dialogo.lista.item(i).data(Qt.ItemDataRole.UserRole) for i in range(dialogo.lista.count())] == [4, 1, 2]
        assert dialogo.cuenta.text() == "1 marcado" and not dialogo.hubo_cambios
        dialogo.lista.item(2).setCheckState(Qt.CheckState.Checked)
        assert sorted(dialogo.elegidos) == [2, 4] and dialogo.cuenta.text() == "2 marcados"
        assert dialogo.hubo_cambios
        dialogo.campo_filtro.setText("22")
        assert [dialogo.lista.item(i).isHidden() for i in range(3)] == [True, True, False]
        dialogo.campo_filtro.clear()
        dialogo.casilla_marcados.setChecked(True)
        assert [dialogo.lista.item(i).isHidden() for i in range(3)] == [False, True, False]
        dialogo.deleteLater()


class TestDialogoEntero:
    """El mínimo del informe se pedía con QInputDialog, que no toma el estilo: con la letra
    grande de la tienda el número salía cortado y el botón decía "Cancel" (2026-12-14)."""

    @pytest.fixture(autouse=True)
    def _qt(self, app):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")

    def test_acepta_solo_un_entero_dentro_de_los_topes(self) -> None:
        from tienda_pos.ui.dialogos import DialogoEntero

        dialogo = DialogoEntero("Informe", "Mínimo", 5, 0, 100, texto_aceptar="Generar PDF")
        assert dialogo.valor == 5 and dialogo.campo.text() == "5"
        dialogo.campo.setText("")
        dialogo.accept()
        assert not dialogo.result() and "entre 0 y 100" in dialogo.error.text()
        dialogo.campo.setText("12")
        dialogo.accept()
        assert dialogo.result() and dialogo.valor == 12
        dialogo.deleteLater()

    def test_las_letras_no_entran(self) -> None:
        from PySide6.QtTest import QTest

        from tienda_pos.ui.dialogos import DialogoEntero

        dialogo = DialogoEntero("Informe", "Mínimo", 5, 0, 100_000)
        dialogo.campo.clear()
        QTest.keyClicks(dialogo.campo, "1a2-3")
        assert dialogo.campo.text() == "123"
        dialogo.deleteLater()
