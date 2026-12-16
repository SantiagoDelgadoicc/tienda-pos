"""Fase 32: categorías de productos y el informe de reposición en PDF.

Lo pidió el cliente el 2026-12-12: un documento con los productos que tienen poco stock o no
tienen, cuánto queda de cada uno, y una categoría en los productos. El mínimo es uno solo para
todo el catálogo (Santiago). Los proveedores están en `test_proveedores.py` (fase 33).
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.db.migrations import CATEGORIAS_INICIALES
from tienda_pos.domain.errors import DatosInvalidos
from tienda_pos.domain.models import Producto
from tienda_pos.repositories import productos as repo_productos
from tienda_pos.services import catalogo


def _producto(conexion, codigo, nombre, stock, por_peso=False, activo=True) -> Producto:
    with transaccion(conexion):
        producto = repo_productos.crear(
            conexion,
            Producto(codigo_barras=codigo, nombre=nombre, precio_clp=1000, stock=stock, por_peso=por_peso),
        )
        if not activo:
            repo_productos.desactivar(conexion, producto.id)
    return producto


def _nuevas(categorias):
    """Las categorías que creó la prueba, sin las tres de la tienda que trae la base."""
    return [c for c in categorias if c.nombre not in CATEGORIAS_INICIALES]


def _categoria_de(conexion, producto: Producto) -> int | None:
    return repo_productos.obtener_por_id(conexion, producto.id).categoria_id


class TestCategorias:
    def test_la_base_trae_las_tres_de_la_tienda(self, conexion) -> None:
        assert [(c.nombre, c.productos) for c in catalogo.listar_categorias(conexion)] == [
            ("Abarrotes", 0), ("Confitería", 0), ("Licorería", 0)
        ]

    def test_crear_limpia_los_espacios(self, conexion, cajero) -> None:
        bebidas = catalogo.crear_categoria(conexion, cajero, "  Bebidas   frías ")
        assert bebidas.nombre == "Bebidas frías"
        assert [c.nombre for c in _nuevas(catalogo.listar_categorias(conexion))] == ["Bebidas frías"]

    @pytest.mark.parametrize("nombre", ["Bebidas", "BEBIDAS", " bebidas "])
    def test_no_se_repite_sin_distinguir_mayusculas(self, conexion, cajero, nombre) -> None:
        catalogo.crear_categoria(conexion, cajero, "Bebidas")
        with pytest.raises(DatosInvalidos, match="Ya existe"):
            catalogo.crear_categoria(conexion, cajero, nombre)

    @pytest.mark.parametrize("nombre", ["", "   ", "x" * 41])
    def test_nombres_que_no_sirven(self, conexion, cajero, nombre) -> None:
        with pytest.raises(DatosInvalidos):
            catalogo.crear_categoria(conexion, cajero, nombre)

    def test_sin_sesion_no(self, conexion) -> None:
        with pytest.raises(DatosInvalidos, match="Inicie sesión"):
            catalogo.crear_categoria(conexion, None, "Bebidas")

    def test_asignar_a_varios_y_quitar(self, conexion, cajero) -> None:
        bebidas = catalogo.crear_categoria(conexion, cajero, "Bebidas")
        cola = _producto(conexion, "1", "Cola", 3)
        agua = _producto(conexion, "2", "Agua", 3)
        catalogo.asignar_categoria(conexion, cajero, [cola.id, agua.id], bebidas.id)
        assert (_categoria_de(conexion, cola), _categoria_de(conexion, agua)) == (bebidas.id, bebidas.id)
        assert _nuevas(catalogo.listar_categorias(conexion))[0].productos == 2
        catalogo.asignar_categoria(conexion, cajero, [agua.id], None)
        assert _categoria_de(conexion, agua) is None

    def test_asignar_una_que_no_existe(self, conexion, cajero) -> None:
        cola = _producto(conexion, "1", "Cola", 3)
        with pytest.raises(DatosInvalidos, match="ya no existe"):
            catalogo.asignar_categoria(conexion, cajero, [cola.id], 999)

    def test_asignar_sin_productos(self, conexion, cajero) -> None:
        bebidas = catalogo.crear_categoria(conexion, cajero, "Bebidas")
        with pytest.raises(DatosInvalidos, match="Seleccione"):
            catalogo.asignar_categoria(conexion, cajero, [], bebidas.id)

    def test_renombrar(self, conexion, cajero) -> None:
        bebidas = catalogo.crear_categoria(conexion, cajero, "Bebidaz")
        catalogo.crear_categoria(conexion, cajero, "Snacks")
        catalogo.renombrar_categoria(conexion, cajero, bebidas.id, "Bebidas")
        assert {c.nombre for c in _nuevas(catalogo.listar_categorias(conexion))} == {"Bebidas", "Snacks"}
        with pytest.raises(DatosInvalidos, match="Ya existe"):
            catalogo.renombrar_categoria(conexion, cajero, bebidas.id, "snacks")

    def test_borrarla_deja_sus_productos_sin_categoria(self, conexion, cajero) -> None:
        bebidas = catalogo.crear_categoria(conexion, cajero, "Bebidas")
        cola = _producto(conexion, "1", "Cola", 3)
        catalogo.asignar_categoria(conexion, cajero, [cola.id], bebidas.id)
        catalogo.eliminar_categoria(conexion, cajero, bebidas.id)
        assert _nuevas(catalogo.listar_categorias(conexion)) == []
        assert repo_productos.obtener_por_id(conexion, cola.id).nombre == "Cola"
        assert _categoria_de(conexion, cola) is None

    def test_editar_un_producto_no_le_borra_la_categoria(self, conexion, cajero) -> None:
        bebidas = catalogo.crear_categoria(conexion, cajero, "Bebidas")
        cola = _producto(conexion, "1", "Cola", 3)
        catalogo.asignar_categoria(conexion, cajero, [cola.id], bebidas.id)
        catalogo.actualizar_producto(conexion, cajero, cola.id, "1", "Cola Zero", 1100, None)
        assert _categoria_de(conexion, cola) == bebidas.id


class TestReposicion:
    def test_el_minimo_por_defecto_es_5(self, conexion) -> None:
        assert catalogo.stock_minimo(conexion) == 5

    def test_fijar_el_minimo(self, conexion, cajero) -> None:
        catalogo.fijar_stock_minimo(conexion, cajero, 12)
        assert catalogo.stock_minimo(conexion) == 12

    @pytest.mark.parametrize("minimo", [-1, True, "5", 100_001])
    def test_minimos_que_no_sirven(self, conexion, cajero, minimo) -> None:
        with pytest.raises(DatosInvalidos):
            catalogo.fijar_stock_minimo(conexion, cajero, minimo)

    def test_que_entra_y_que_no(self, conexion, cajero) -> None:
        _producto(conexion, "1", "Justo en el mínimo", 5)
        _producto(conexion, "2", "Sin stock", 0)
        _producto(conexion, "3", "Vendido sin cargar", -2)
        _producto(conexion, "4", "Con de sobra", 6)
        _producto(conexion, "5", "Pan (por peso)", 0, por_peso=True)
        _producto(conexion, "6", "Dado de baja", 0, activo=False)
        nombres = {p.nombre for p in catalogo.productos_para_reponer(conexion)}
        assert nombres == {"Justo en el mínimo", "Sin stock", "Vendido sin cargar"}

    def test_ordenado_por_categoria_y_los_sin_categoria_al_final(self, conexion, cajero) -> None:
        snacks = catalogo.crear_categoria(conexion, cajero, "Snacks")
        bebidas = catalogo.crear_categoria(conexion, cajero, "Bebidas")
        papas = _producto(conexion, "1", "Papas", 1)
        suelto = _producto(conexion, "2", "Bolsas", 1)
        cola = _producto(conexion, "3", "Cola", 1)
        agua = _producto(conexion, "4", "Agua", 1)
        catalogo.asignar_categoria(conexion, cajero, [papas.id], snacks.id)
        catalogo.asignar_categoria(conexion, cajero, [cola.id, agua.id], bebidas.id)
        assert [p.nombre for p in catalogo.productos_para_reponer(conexion)] == [
            "Agua", "Cola", "Papas", "Bolsas"
        ]
        assert suelto.categoria_id is None

    def test_sigue_al_minimo_guardado(self, conexion, cajero) -> None:
        _producto(conexion, "1", "Cola", 8)
        assert catalogo.productos_para_reponer(conexion) == []
        catalogo.fijar_stock_minimo(conexion, cajero, 10)
        assert [p.nombre for p in catalogo.productos_para_reponer(conexion)] == ["Cola"]


class TestMinimoDeCadaProducto:
    """El cliente, el 2026-12-12: el mínimo va en la ficha de cada producto."""

    def test_cada_uno_con_el_suyo_y_los_demas_con_el_general(self, conexion, cajero) -> None:
        cigarros = _producto(conexion, "1", "Cigarros", 8)
        latas = _producto(conexion, "2", "Latas", 8)
        poco = _producto(conexion, "3", "Pocas", 4)
        catalogo.fijar_stock_minimo_de(conexion, cajero, [cigarros.id], 10)
        catalogo.fijar_stock_minimo_de(conexion, cajero, [poco.id], 2)
        # Cigarros: 8 <= 10, sí. Latas: 8 > 5 (general), no. Pocas: 4 > 2 (el suyo), no.
        assert [p.nombre for p in catalogo.productos_para_reponer(conexion)] == ["Cigarros"]
        assert latas.stock_minimo is None

    def test_sin_el_suyo_vuelve_al_general(self, conexion, cajero) -> None:
        cola = _producto(conexion, "1", "Cola", 4)
        catalogo.fijar_stock_minimo_de(conexion, cajero, [cola.id], 2)
        assert catalogo.productos_para_reponer(conexion) == []
        catalogo.fijar_stock_minimo_de(conexion, cajero, [cola.id], None)
        assert [p.nombre for p in catalogo.productos_para_reponer(conexion)] == ["Cola"]

    def test_a_varios_de_una_vez(self, conexion, cajero) -> None:
        a = _producto(conexion, "1", "A", 1)
        b = _producto(conexion, "2", "B", 1)
        catalogo.fijar_stock_minimo_de(conexion, cajero, [a.id, b.id], 0)
        assert {repo_productos.obtener_por_id(conexion, i).stock_minimo for i in (a.id, b.id)} == {0}

    @pytest.mark.parametrize("minimo", [-1, True, "3", 100_001])
    def test_minimos_que_no_sirven(self, conexion, cajero, minimo) -> None:
        cola = _producto(conexion, "1", "Cola", 4)
        with pytest.raises(DatosInvalidos):
            catalogo.fijar_stock_minimo_de(conexion, cajero, [cola.id], minimo)

    def test_editar_el_producto_no_le_borra_el_minimo(self, conexion, cajero) -> None:
        cola = _producto(conexion, "1", "Cola", 4)
        catalogo.fijar_stock_minimo_de(conexion, cajero, [cola.id], 7)
        catalogo.actualizar_producto(conexion, cajero, cola.id, "1", "Cola Zero", 1100, None)
        assert repo_productos.obtener_por_id(conexion, cola.id).stock_minimo == 7


class TestMigracion:
    def test_una_base_de_la_version_8_pasa_a_la_9_sin_tocar_lo_que_habia(self) -> None:
        from tienda_pos.db.migrations import _MIGRACIONES, VERSION_ESQUEMA, aplicar_migraciones

        antigua = sqlite3.connect(":memory:")
        antigua.row_factory = sqlite3.Row
        antigua.execute("PRAGMA foreign_keys = ON")
        for version in range(1, 9):
            _MIGRACIONES[version](antigua)
        antigua.execute("PRAGMA user_version = 8")
        antigua.execute(
            "INSERT INTO producto (codigo_barras, nombre, precio_clp, stock, es_cigarro) "
            "VALUES ('7801', 'Rubios', 5200, 3, 1)"
        )
        antigua.commit()

        assert aplicar_migraciones(antigua) == VERSION_ESQUEMA
        producto = repo_productos.obtener_por_codigo(antigua, "7801")
        assert (producto.nombre, producto.stock, producto.es_cigarro) == ("Rubios", 3, True)
        assert producto.categoria_id is None and producto.stock_minimo is None
        nombres = [f[0] for f in antigua.execute("SELECT nombre FROM categoria ORDER BY id")]
        assert nombres == list(CATEGORIAS_INICIALES)


class TestPorLaRed:
    def test_la_caja_2_usa_categorias_y_el_informe(self) -> None:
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
            cola = _producto(conexion, "1", "Cola", 2)
            local = SesionLocal(conexion)
            puerto = _puerto_libre()
            with ServidorTienda(local, host="127.0.0.1", puerto=puerto):
                remota = SesionRemota("127.0.0.1", puerto)
                bebidas = remota.crear_categoria(ana, "Bebidas")
                remota.asignar_categoria(ana, [cola.id], bebidas.id)
                remota.renombrar_categoria(ana, bebidas.id, "Bebidas y jugos")
                assert [(c.nombre, c.productos) for c in _nuevas(remota.listar_categorias())] == [
                    ("Bebidas y jugos", 1)
                ]
                remota.fijar_stock_minimo(ana, 3)
                assert remota.stock_minimo() == 3
                remota.fijar_stock_minimo_de(ana, [cola.id], 1)
                assert remota.productos_para_reponer() == []
                remota.fijar_stock_minimo_de(ana, [cola.id], None)
                (reponer,) = remota.productos_para_reponer()
                assert (reponer.nombre, reponer.categoria_id) == ("Cola", bebidas.id)
                with pytest.raises(DatosInvalidos, match="Ya existe"):
                    remota.crear_categoria(ana, "bebidas y jugos")
                remota.eliminar_categoria(ana, bebidas.id)
                assert _nuevas(remota.listar_categorias()) == []
        finally:
            conexion.close()


# ------------------------------------------------------------------------------- el PDF

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestPdf:
    @pytest.fixture(autouse=True)
    def _qt(self, app):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")

    def _productos(self) -> list[Producto]:
        P = lambda n, s, c=None: Producto(codigo_barras=n[:3], nombre=n, precio_clp=1, stock=s, categoria_id=c)  # noqa: E731
        return [P("Cola", 2, 1), P("Papas", -3, 2), P("Bolsas", 0)]

    def test_agrupa_por_categoria_con_los_sin_categoria_al_final(self) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        grupos = inf.agrupar(self._productos(), {1: "Bebidas", 2: "Snacks"})
        assert [(n, [p.nombre for p in g]) for n, g in grupos] == [
            ("Bebidas", ["Cola"]), ("Snacks", ["Papas"]), ("Sin categoría", ["Bolsas"])
        ]

    def test_el_html_dice_cuanto_queda_y_marca_los_negativos(self) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        html = inf.html_del_informe(self._productos(), {1: "Bebidas", 2: "Snacks"}, 5, datetime(2026, 12, 12, 9, 30))
        assert "12 de diciembre de 2026, 09:30" in html and "mínimo general es 5" in html
        assert "Productos por reponer: <b>3</b>" in html
        # Lo que se acabó va en negrita, no en color: el informe es en blanco y negro.
        assert "<b>-3</b>" in html and "<b>0</b>" in html and "color:#b" not in html
        assert "vendida sin estar cargada" in html

    def test_escribe_el_pdf(self, tmp_path) -> None:
        from tienda_pos.ui import informe_reposicion as inf

        ruta = inf.generar_pdf(self._productos(), {}, 5, tmp_path, datetime(2026, 12, 12, 9, 30))
        assert ruta.name == "Reposición 2026-12-12 0930.pdf"
        assert ruta.read_bytes().startswith(b"%PDF")


# ------------------------------------------------------------------------------- pantalla


class TestPantalla:
    @pytest.fixture
    def vista(self, como_admin, conexion):
        como_admin.mostrar_productos()
        return como_admin.vista_productos

    def _fila_de(self, vista, nombre) -> int:
        return next(f for f in range(vista.tabla.rowCount()) if vista.tabla.item(f, 1).text() == nombre)

    def test_la_columna_y_el_filtro_de_categoria(self, vista, conexion) -> None:
        from tienda_pos.ui import productos_view as pv

        admin = vista.usuario
        bebidas = catalogo.crear_categoria(conexion, admin, "Bebidas")
        cola = next(p for p in catalogo.listar(conexion) if p.nombre.startswith("Bebida Cola 1.5"))
        catalogo.asignar_categoria(conexion, admin, [cola.id], bebidas.id)
        vista.recargar()
        assert vista.tabla.item(self._fila_de(vista, cola.nombre), pv.COL_CATEGORIA).text() == "Bebidas"
        vista.filtro_categoria.setCurrentIndex(vista.filtro_categoria.findData(bebidas.id))
        assert vista.tabla.rowCount() == 1
        vista.filtro_categoria.setCurrentIndex(vista.filtro_categoria.findData("ninguna"))
        assert vista.tabla.rowCount() == len(catalogo.listar(conexion)) - 1

    def test_poner_una_categoria_nueva_a_varios_de_una_vez(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import productos_view as pv

        class Falso:
            ASIGNAR, RENOMBRAR, BORRAR = pv.DialogoCategoria.ASIGNAR, "r", "b"

            def __init__(self, cantidad, categorias, padre=None):
                Falso.cantidad = cantidad
                self.accion = self.ASIGNAR
                self.categoria = "Lácteos"

            def exec(self):
                return True

        monkeypatch.setattr(pv, "DialogoCategoria", Falso)
        vista.campo_filtro.setText("leche")
        for fila in range(vista.tabla.rowCount()):
            vista.tabla.selectRow(fila) if fila == 0 else vista.tabla.selectionModel().select(
                vista.tabla.model().index(fila, 0),
                vista.tabla.selectionModel().SelectionFlag.Select | vista.tabla.selectionModel().SelectionFlag.Rows,
            )
        marcados = vista.tabla.rowCount()
        vista.cambiar_categoria()
        assert Falso.cantidad == marcados > 1
        (lacteos,) = _nuevas(catalogo.listar_categorias(conexion))
        assert (lacteos.nombre, lacteos.productos) == ("Lácteos", marcados)

    def test_borrar_una_categoria_pregunta_y_no_borra_productos(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import dialogos
        from tienda_pos.ui import productos_view as pv

        admin = vista.usuario
        bebidas = catalogo.crear_categoria(conexion, admin, "Bebidas")
        antes = len(catalogo.listar(conexion))
        vista.recargar()

        class Falso:
            ASIGNAR, RENOMBRAR, BORRAR = "a", "r", pv.DialogoCategoria.BORRAR

            def __init__(self, *a, **k):
                self.accion = self.BORRAR

            def existente(self):
                return next(c for c in vista._categorias if c.id == bebidas.id)

            def exec(self):
                return True

        preguntas: list[str] = []
        monkeypatch.setattr(pv, "DialogoCategoria", Falso)
        monkeypatch.setattr(dialogos, "confirmar", lambda _p, _t, texto, **k: preguntas.append(texto) or True)
        vista.tabla.selectRow(0)
        vista.cambiar_categoria()
        assert "no se borra ningún producto" in preguntas[0]
        assert _nuevas(catalogo.listar_categorias(conexion)) == []
        assert len(catalogo.listar(conexion)) == antes

    def test_el_dialogo_reconoce_una_categoria_existente(self, vista) -> None:
        from tienda_pos.domain.models import Categoria
        from tienda_pos.ui import productos_view as pv

        dialogo = pv.DialogoCategoria(3, [Categoria("Bebidas", 1, 4)], vista)
        assert dialogo.existente().nombre == "Bebidas"
        assert dialogo.boton_borrar.isEnabled()
        dialogo.campo.setCurrentIndex(0)  # (Sin categoría)
        assert dialogo.existente() is None and not dialogo.boton_borrar.isEnabled()
        dialogo.deleteLater()

    def test_la_categoria_se_elige_de_la_lista_y_nueva_la_agrega(self, vista, monkeypatch) -> None:
        """Se elige, no se escribe (2026-12-14): así no nacen "Abarrote" y "abarrotes"."""
        from tienda_pos.domain.models import Categoria
        from tienda_pos.ui import dialogos
        from tienda_pos.ui import productos_view as pv

        dialogo = pv.DialogoCategoria(3, [Categoria("Bebidas", 1, 4)], vista)
        assert not dialogo.campo.isEditable()
        monkeypatch.setattr(dialogos, "pedir_texto", lambda *a, **k: "  Lácteos ")
        pv.agregar_categoria(dialogo.campo, dialogo)
        assert dialogo.categoria == "Lácteos" and dialogo.existente() is None
        monkeypatch.setattr(dialogos, "pedir_texto", lambda *a, **k: "bebidas")
        pv.agregar_categoria(dialogo.campo, dialogo)
        assert dialogo.categoria == "Bebidas" and dialogo.campo.count() == 3  # no la repite
        monkeypatch.setattr(dialogos, "pedir_texto", lambda *a, **k: None)
        pv.agregar_categoria(dialogo.campo, dialogo)
        assert dialogo.categoria == "Bebidas"
        dialogo.deleteLater()

    def test_el_formulario_del_producto_lleva_la_categoria(self, vista) -> None:
        from tienda_pos.domain.models import Categoria
        from tienda_pos.ui import productos_view as pv

        producto = Producto(codigo_barras="1", nombre="Cola", precio_clp=1, stock=1, categoria_id=2)
        dialogo = pv.DialogoProducto(vista, producto, [Categoria("Aseo", 1), Categoria("Bebidas", 2)])
        assert dialogo.categoria == "Bebidas"
        dialogo.campo_categoria.setCurrentIndex(0)
        assert dialogo.categoria == ""
        dialogo.deleteLater()

    def test_el_formulario_lleva_el_minimo_y_lo_oculta_si_es_por_peso(self, vista) -> None:
        from tienda_pos.ui import productos_view as pv

        producto = Producto(codigo_barras="1", nombre="Cola", precio_clp=1, stock=1, stock_minimo=8)
        dialogo = pv.DialogoProducto(vista, producto, minimo_general=5)
        assert dialogo.stock_minimo == 8
        assert dialogo.campo_minimo.placeholderText() == "5"
        dialogo.campo_minimo.setText("")
        assert dialogo.stock_minimo is None
        dialogo.casilla_peso.setChecked(True)
        assert dialogo.campo_minimo.isHidden()
        dialogo.deleteLater()

    def test_editar_guarda_el_minimo_del_formulario(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import productos_view as pv

        real = pv.DialogoProducto

        def formulario(padre, producto, **kwargs):
            dialogo = real(padre, producto, **kwargs)
            dialogo.campo_minimo.setText("12")
            dialogo.exec = lambda: True
            return dialogo

        monkeypatch.setattr(pv, "DialogoProducto", formulario)
        vista.tabla.selectRow(0)
        elegido = vista._seleccionado()
        vista.editar()
        assert repo_productos.obtener_por_id(conexion, elegido.id).stock_minimo == 12

    def test_el_informe_guarda_el_minimo_y_abre_el_pdf(self, vista, conexion, monkeypatch, tmp_path) -> None:
        from tienda_pos.ui import dialogos, informe_reposicion

        abiertos: list = []
        monkeypatch.setattr(dialogos, "pedir_entero", lambda *a, **k: 999)
        monkeypatch.setattr(informe_reposicion, "carpeta_de_informes", lambda: tmp_path)
        monkeypatch.setattr(informe_reposicion, "abrir", lambda ruta: abiertos.append(ruta) or True)
        vista.informe_reposicion()
        assert catalogo.stock_minimo(conexion) == 999
        (ruta,) = abiertos
        assert ruta.parent == tmp_path and ruta.read_bytes().startswith(b"%PDF")

    def test_sin_nada_que_reponer_lo_dice(self, vista, conexion, monkeypatch) -> None:
        from tienda_pos.ui import dialogos, informe_reposicion

        avisos: list[str] = []
        monkeypatch.setattr(dialogos, "pedir_entero", lambda *a, **k: 0)
        monkeypatch.setattr(dialogos, "mostrar_info", lambda _p, texto, *a, **k: avisos.append(texto))
        monkeypatch.setattr(informe_reposicion, "abrir", lambda ruta: pytest.fail("no debía abrir nada"))
        sin_stock = [p for p in catalogo.listar(conexion) if not p.por_peso and p.stock <= 0]
        if sin_stock:
            pytest.skip("el catálogo de ejemplo tiene productos sin stock")
        vista.informe_reposicion()
        assert "No hay nada que reponer" in avisos[0]
