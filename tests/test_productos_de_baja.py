"""Fase 29: un producto dado de baja ya no deja su código ocupado a escondidas.

Lo que pasó en la tienda: un "lays" dado de baja el 2026-09-14 siguió ocupando su código. Se
escaneó once veces como "no encontrado", y al cargarlo de nuevo el programa decía "ya existe"
sin que apareciera en ninguna lista. Terminaron cargándolo con un código inventado. Lo mismo,
todo indica, con un Raid el 2026-10-24.
"""

from __future__ import annotations

import os

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.domain.errors import (
    DatosInvalidos,
    ProductoDeBaja,
    ProductoDuplicado,
    ProductoNoEncontrado,
)
from tienda_pos.domain.models import MedioPago
from tienda_pos.repositories import codigos as repo_codigos
from tienda_pos.repositories import productos as repo_productos
from tienda_pos.services import catalogo
from tienda_pos.services import venta as servicio_venta

LAYS = "7802000021763"


@pytest.fixture
def lays_de_baja(conexion, cajero):
    """Un "lays" vendido una vez y después dado de baja, como en la tienda."""
    lays = catalogo.crear_producto(conexion, cajero, LAYS, "lays", 2400, 3)
    carrito = servicio_venta.Carrito()
    carrito.agregar(lays)
    servicio_venta.cerrar_venta(conexion, carrito, caja="Caja 1", medio_pago=MedioPago.EFECTIVO)
    catalogo.desactivar_producto(conexion, cajero, lays.id)
    return lays


class TestEscanear:
    def test_dice_de_que_producto_era(self, conexion, lays_de_baja) -> None:
        with pytest.raises(ProductoDeBaja) as error:
            catalogo.consultar_por_codigo(conexion, LAYS)
        assert "«lays»" in str(error.value) and "dado de baja" in str(error.value)

    def test_para_las_pantallas_de_siempre_sigue_siendo_no_encontrado(
        self, conexion, lays_de_baja
    ) -> None:
        with pytest.raises(ProductoNoEncontrado):
            catalogo.consultar_por_codigo(conexion, LAYS)

    def test_queda_en_pendientes_como_antes(self, conexion, lays_de_baja) -> None:
        with pytest.raises(ProductoDeBaja):
            catalogo.consultar_por_codigo(conexion, LAYS)
        assert LAYS in [c.codigo for c in repo_codigos.listar_pendientes(conexion)]

    def test_un_codigo_que_nunca_existio_sigue_igual(self, conexion) -> None:
        with pytest.raises(ProductoNoEncontrado) as error:
            catalogo.consultar_por_codigo(conexion, "7790000000000")
        assert not isinstance(error.value, ProductoDeBaja)


class TestCrear:
    def test_sin_permiso_no_crea_otro_y_dice_cual_es(self, conexion, cajero, lays_de_baja) -> None:
        with pytest.raises(ProductoDeBaja) as error:
            catalogo.crear_producto(conexion, cajero, LAYS, "Lays queso cheddar", 2500, 10)
        assert "«lays»" in str(error.value)
        assert catalogo.listar(conexion) == []

    def test_reactivar_trae_de_vuelta_el_mismo_producto_con_los_datos_nuevos(
        self, conexion, cajero, lays_de_baja
    ) -> None:
        with pytest.raises(ProductoDeBaja):
            catalogo.consultar_por_codigo(conexion, LAYS)  # queda pendiente

        vuelto = catalogo.crear_producto(
            conexion, cajero, LAYS, "Lays queso cheddar", 2500, 10, reactivar=True
        )
        assert vuelto.id == lays_de_baja.id
        assert (vuelto.nombre, vuelto.precio_clp, vuelto.stock) == ("Lays queso cheddar", 2500, 10)
        assert catalogo.consultar_por_codigo(conexion, LAYS).nombre == "Lays queso cheddar"
        # Ya no es un pendiente, y la venta de septiembre sigue siendo de este producto.
        assert LAYS not in [c.codigo for c in repo_codigos.listar_pendientes(conexion)]
        lineas = conexion.execute(
            "SELECT nombre FROM venta_linea WHERE producto_id = ?", (vuelto.id,)
        ).fetchall()
        assert [l[0] for l in lineas] == ["lays"]  # el historial guarda el nombre de entonces

    def test_reactivar_respeta_peso_y_cigarro(self, conexion, cajero, lays_de_baja) -> None:
        vuelto = catalogo.crear_producto(
            conexion, cajero, LAYS, "Cajetilla", 4000, 5, es_cigarro=True, reactivar=True
        )
        assert vuelto.es_cigarro and not vuelto.por_peso

    def test_reactivar_valida_los_datos_igual(self, conexion, cajero, lays_de_baja) -> None:
        with pytest.raises(DatosInvalidos):
            catalogo.crear_producto(conexion, cajero, LAYS, "  ", 2500, 10, reactivar=True)
        assert not repo_productos.obtener_por_id(conexion, lays_de_baja.id).activo

    def test_reactivar_con_un_codigo_libre_crea_normal(self, conexion, cajero) -> None:
        nuevo = catalogo.crear_producto(conexion, cajero, "7790000000024", "Nuevo", 990, 1, reactivar=True)
        assert nuevo.activo and nuevo.nombre == "Nuevo"

    def test_un_codigo_activo_dice_de_quien_es(self, conexion, cajero, productos) -> None:
        with pytest.raises(ProductoDuplicado) as error:
            catalogo.crear_producto(conexion, cajero, "7801234000019", "Otra leche", 1000, 1)
        assert "«Leche Entera 1 L»" in str(error.value)

    def test_reactivar_no_pisa_un_producto_activo(self, conexion, cajero, productos) -> None:
        with pytest.raises(ProductoDuplicado):
            catalogo.crear_producto(
                conexion, cajero, "7801234000019", "Otra leche", 1000, 1, reactivar=True
            )
        assert catalogo.consultar_por_codigo(conexion, "7801234000019").nombre == "Leche Entera 1 L"


class TestCambiarElCodigo:
    def test_al_codigo_de_uno_dado_de_baja_explica_que_hacer(
        self, conexion, cajero, lays_de_baja
    ) -> None:
        # Lo que habría querido hacer la tienda: darle al "lays queso cheddar" su código real.
        cheddar = catalogo.crear_producto(conexion, cajero, "", "lays queso cheddar", 2500, 10)
        with pytest.raises(DatosInvalidos) as error:
            catalogo.actualizar_producto(
                conexion, cajero, cheddar.id, LAYS, "lays queso cheddar", 2500, None
            )
        assert "«lays»" in str(error.value) and "dado de baja" in str(error.value)

    def test_al_codigo_de_uno_activo_dice_de_quien_es(self, conexion, cajero, productos) -> None:
        pan = repo_productos.obtener_por_codigo(conexion, "7801234000026")
        with pytest.raises(ProductoDuplicado) as error:
            catalogo.actualizar_producto(
                conexion, cajero, pan.id, "7801234000019", pan.nombre, pan.precio_clp, None
            )
        assert "«Leche Entera 1 L»" in str(error.value)

    def test_sin_cambiar_el_codigo_no_se_queja(self, conexion, cajero, productos) -> None:
        pan = repo_productos.obtener_por_codigo(conexion, "7801234000026")
        catalogo.actualizar_producto(conexion, cajero, pan.id, pan.codigo_barras, "Pan", 2000, None)
        assert catalogo.consultar_por_codigo(conexion, pan.codigo_barras).nombre == "Pan"


class TestPorLaRed:
    """La caja 2 recibe el mismo error, con su mensaje, y puede pedir reactivar."""

    @pytest.fixture
    def red(self):
        """Un servidor de verdad en este equipo, y una caja secundaria conectada a él."""
        from tienda_pos.db.inicio import abrir_base_datos
        from tienda_pos.domain.models import Rol
        from tienda_pos.red.cliente import SesionRemota
        from tienda_pos.red.servidor import ServidorTienda
        from tienda_pos.red.sesion import SesionLocal
        from tienda_pos.services import auth

        from .test_red import _puerto_libre

        conexion = abrir_base_datos(":memory:", con_datos_demo=False, compartida_entre_hilos=True)
        with transaccion(conexion):
            admin = auth.crear_usuario(conexion, "Administrador", Rol.ADMIN, "1234")
        local = SesionLocal(conexion)
        puerto = _puerto_libre()
        with ServidorTienda(local, host="127.0.0.1", puerto=puerto):
            yield SesionRemota("127.0.0.1", puerto), local, admin
        conexion.close()

    def test_escanear_y_reactivar_desde_la_secundaria(self, red) -> None:
        remota, local, admin = red
        lays = local.crear_producto(admin, LAYS, "lays", 2400, 3)
        local.desactivar_producto(admin, lays.id)

        with pytest.raises(ProductoDeBaja) as error:
            remota.consultar_por_codigo(LAYS)
        assert "«lays»" in str(error.value)
        with pytest.raises(ProductoDeBaja):
            remota.crear_producto(admin, LAYS, "Lays cheddar", 2500, 10)

        vuelto = remota.crear_producto(admin, LAYS, "Lays cheddar", 2500, 10, reactivar=True)
        assert vuelto.id == lays.id
        assert local.consultar_por_codigo(LAYS).nombre == "Lays cheddar"


# ------------------------------------------------------------------------------- pantallas

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestPantallas:
    @pytest.fixture
    def productos_ui(self, como_admin):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")
        como_admin.mostrar_productos()
        return como_admin.vista_productos

    def _formulario(self, monkeypatch, datos):
        from tienda_pos.ui import productos_view

        class Falso:
            def __init__(self, *_a, **_k):
                self.datos = datos
                self.es_cigarro = False

            def exec(self) -> bool:
                return True

        monkeypatch.setattr(productos_view, "DialogoProducto", Falso)

    def _baja_en_la_demo(self, conexion) -> None:
        from tienda_pos.domain.models import Producto

        with transaccion(conexion):
            lays = repo_productos.crear(
                conexion, Producto(codigo_barras=LAYS, nombre="lays", precio_clp=2400, stock=3)
            )
            repo_productos.desactivar(conexion, lays.id)

    def test_productos_pregunta_y_reactiva(self, productos_ui, conexion, monkeypatch) -> None:
        from tienda_pos.ui import dialogos

        self._baja_en_la_demo(conexion)
        preguntas: list[str] = []
        monkeypatch.setattr(
            dialogos, "confirmar", lambda _p, _t, texto, **_k: preguntas.append(texto) or True
        )
        self._formulario(monkeypatch, (LAYS, "Lays cheddar", 2500, 10, False))
        productos_ui.crear()

        assert "«lays»" in preguntas[0] and "activarlo" in preguntas[0]
        assert catalogo.consultar_por_codigo(conexion, LAYS).nombre == "Lays cheddar"
        productos_ui.campo_filtro.setText("cheddar")
        assert productos_ui.tabla.rowCount() == 1

    def test_productos_si_dicen_que_no_no_toca_nada(
        self, productos_ui, conexion, monkeypatch
    ) -> None:
        from tienda_pos.ui import dialogos

        self._baja_en_la_demo(conexion)
        monkeypatch.setattr(dialogos, "confirmar", lambda *a, **k: False)
        self._formulario(monkeypatch, (LAYS, "Lays cheddar", 2500, 10, False))
        productos_ui.crear()
        with pytest.raises(ProductoDeBaja):
            catalogo.consultar_por_codigo(conexion, LAYS)

    def test_la_venta_dice_que_esta_dado_de_baja(self, ventana, conexion, monkeypatch) -> None:
        from tienda_pos.ui import dialogos

        self._baja_en_la_demo(conexion)
        errores: list[tuple[str, str]] = []
        monkeypatch.setattr(
            dialogos, "mostrar_error", lambda _p, texto, titulo="": errores.append((titulo, texto))
        )
        abiertos: list[str] = []
        monkeypatch.setattr(
            ventana.vista_venta, "_codigo_no_encontrado", lambda codigo: abiertos.append(codigo)
        )
        ventana.vista_venta.agregar_por_codigo(LAYS)

        assert ventana.vista_venta.carrito.esta_vacio
        assert abiertos == []  # no es "este producto no está en el catálogo"
        titulo, texto = errores[0]
        assert titulo == "Producto dado de baja"
        assert "«lays»" in texto and "Productos" in texto
