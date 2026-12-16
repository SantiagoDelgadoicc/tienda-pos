"""Fase 31: accesos rápidos a lo que se vende por peso, en la pantalla de venta.

Lo pidió el cliente el 2026-12-12: en el hueco de la columna de la derecha, buscar solo entre
los productos por peso y tener "cuadraditos" para el pan, como en su programa antiguo.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.domain.models import LineaVenta, MedioPago, Producto, Venta
from tienda_pos.repositories import productos as repo_productos
from tienda_pos.repositories import ventas as repo_ventas
from tienda_pos.services import catalogo


def _crear(conexion, codigo, nombre, por_peso=True, activo=True) -> Producto:
    with transaccion(conexion):
        producto = repo_productos.crear(
            conexion,
            Producto(codigo_barras=codigo, nombre=nombre, precio_clp=1000, stock=0, por_peso=por_peso),
        )
        if not activo:
            repo_productos.desactivar(conexion, producto.id)
    return producto


def _vender(conexion, producto: Producto, veces: int, hace_dias: int = 0) -> None:
    fecha = (datetime.now() - timedelta(days=hace_dias)).replace(microsecond=0)
    with transaccion(conexion):
        for _ in range(veces):
            repo_ventas.insertar(
                conexion,
                Venta(
                    folio=repo_ventas.siguiente_folio(conexion),
                    fecha_hora=fecha,
                    subtotal_clp=100,
                    descuento_clp=0,
                    total_clp=100,
                    medio_pago=MedioPago.EFECTIVO,
                    lineas=[
                        LineaVenta(
                            producto_id=producto.id,
                            codigo_barras=producto.codigo_barras,
                            nombre=producto.nombre,
                            precio_unit_clp=1000,
                            cantidad=1,
                            subtotal_clp=100,
                            gramos=100,
                        )
                    ],
                ),
            )


class TestLista:
    def test_solo_los_por_peso_y_activos(self, conexion) -> None:
        _crear(conexion, "2000001", "Pan")
        _crear(conexion, "7801234000019", "Leche", por_peso=False)
        _crear(conexion, "2000002", "Jamón de baja", activo=False)
        assert [p.nombre for p in catalogo.productos_por_peso(conexion)] == ["Pan"]

    def test_los_mas_vendidos_del_mes_primero(self, conexion) -> None:
        jamon = _crear(conexion, "2000001", "Jamón")
        pan = _crear(conexion, "2000002", "Pan")
        _crear(conexion, "2000003", "Apio")
        _vender(conexion, jamon, 2)
        _vender(conexion, pan, 5)
        assert [p.nombre for p in catalogo.productos_por_peso(conexion)] == ["Pan", "Jamón", "Apio"]

    def test_lo_vendido_hace_mas_de_un_mes_no_cuenta(self, conexion) -> None:
        jamon = _crear(conexion, "2000001", "Jamón")
        _crear(conexion, "2000002", "Pan")
        _vender(conexion, jamon, 9, hace_dias=catalogo.DIAS_ACCESOS_RAPIDOS + 5)
        # Sin ventas recientes, por nombre.
        assert [p.nombre for p in catalogo.productos_por_peso(conexion)] == ["Jamón", "Pan"]

    def test_sin_productos_por_peso_la_lista_esta_vacia(self, conexion) -> None:
        _crear(conexion, "7801234000019", "Leche", por_peso=False)
        assert catalogo.productos_por_peso(conexion) == []

    def test_cruza_la_red(self) -> None:
        from tienda_pos.db.inicio import abrir_base_datos
        from tienda_pos.red.cliente import SesionRemota
        from tienda_pos.red.servidor import ServidorTienda
        from tienda_pos.red.sesion import SesionLocal

        from .test_red import _puerto_libre

        conexion = abrir_base_datos(":memory:", con_datos_demo=False, compartida_entre_hilos=True)
        try:
            _crear(conexion, "2000001", "Pan")
            local = SesionLocal(conexion)
            puerto = _puerto_libre()
            with ServidorTienda(local, host="127.0.0.1", puerto=puerto):
                remota = SesionRemota("127.0.0.1", puerto)
                assert [p.nombre for p in remota.productos_por_peso()] == ["Pan"]
        finally:
            conexion.close()


# ------------------------------------------------------------------------------- pantalla

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestPantalla:
    @pytest.fixture
    def vista(self, ventana, monkeypatch):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")
        vista = ventana.vista_venta
        pedidos: list[str] = []
        monkeypatch.setattr(
            vista, "pedir_gramos", lambda nombre, *a, **k: pedidos.append(nombre) or (250, None)
        )
        vista.pedidos = pedidos
        ventana.resize(1366, 768)
        ventana.show()
        ventana.mostrar_venta()
        vista.cargar_por_peso()
        return vista

    @staticmethod
    def _filas(vista) -> list[str]:
        return [vista.lista_peso.item(i).text() for i in range(vista.lista_peso.count())]

    def test_la_lista_se_ve_en_el_hueco_con_el_precio_del_kilo(self, vista) -> None:
        from tienda_pos.ui.venta_view import _PRECIO

        assert not vista.tarjeta_peso.isHidden()
        assert {"Jamón pierna", "Pan batido"} <= set(self._filas(vista))
        jamon = next(vista.lista_peso.item(i) for i in range(vista.lista_peso.count())
                     if vista.lista_peso.item(i).text() == "Jamón pierna")
        assert jamon.data(_PRECIO) == "$7.990/kg"

    def test_sin_productos_por_peso_no_se_ve(self, vista, monkeypatch) -> None:
        monkeypatch.setattr(vista._sesion, "productos_por_peso", lambda: [])
        vista.cargar_por_peso()
        assert vista.tarjeta_peso.isHidden()

    def test_filtra_sin_tildes_ni_mayusculas(self, vista) -> None:
        vista.campo_peso.setText("JAMON")
        assert self._filas(vista) == ["Jamón pierna"]

    def test_varias_palabras_en_cualquier_orden(self, vista) -> None:
        vista.campo_peso.setText("pierna jam")
        assert self._filas(vista) == ["Jamón pierna"]

    def test_si_nada_coincide_lo_dice(self, vista) -> None:
        vista.campo_peso.setText("zzz")
        assert self._filas(vista) == []
        assert vista.lista_peso.isHidden()
        assert not vista.sin_coincidencias_peso.isHidden()

    def test_un_clic_en_una_fila_lo_pesa_y_lo_agrega(self, vista) -> None:
        vista.campo_peso.setText("pan")
        vista.lista_peso.itemClicked.emit(vista.lista_peso.item(0))
        assert vista.pedidos == ["Pan batido"]
        assert [linea.nombre for linea in vista.carrito.lineas] == ["Pan batido"]
        assert vista.campo_peso.text() == ""

    def test_enter_agrega_el_marcado(self, vista) -> None:
        vista.campo_peso.setText("jamon")
        assert vista.lista_peso.currentRow() == 0
        vista.campo_peso.returnPressed.emit()
        assert vista.pedidos == ["Jamón pierna"]

    def test_las_flechas_recorren_la_lista_sin_soltar_el_buscador(self, vista) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        vista.campo_peso.setFocus()
        QTest.keyClick(vista.campo_peso, Qt.Key.Key_Down)
        QTest.keyClick(vista.campo_peso, Qt.Key.Key_Down)
        assert vista.lista_peso.currentRow() == 1
        segundo = vista.lista_peso.item(1).text()
        QTest.keyClick(vista.campo_peso, Qt.Key.Key_Return)
        assert vista.pedidos == [segundo]

    def test_escape_limpia_y_vuelve_al_escaneo(self, vista) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        vista.campo_peso.setFocus()
        vista.campo_peso.setText("pan")
        QTest.keyClick(vista.campo_peso, Qt.Key.Key_Escape)
        assert vista.campo_peso.text() == ""

    def test_la_lista_no_le_quita_el_foco_a_la_pistola(self, vista) -> None:
        from PySide6.QtCore import Qt

        assert vista.lista_peso.focusPolicy() == Qt.FocusPolicy.NoFocus

    def test_el_aviso_no_tapa_la_lista_por_peso(self, vista) -> None:
        # Desde el 2026-12-16 el aviso va en la cabecera del carrito, no en esta columna.
        vista._avisar("Venta N° 1 registrada", exito=True)
        assert not vista.tarjeta_peso.isAncestorOf(vista.mensaje)
        assert vista.mensaje.parentWidget() is vista.etiqueta_articulos.parentWidget()

    def test_nunca_aplasta_la_tarjeta_de_cobro(self, vista) -> None:
        # Muchos productos en el carrito y el aviso a la vista: la tarjeta de cobro conserva
        # su alto, y la lista se conforma con lo que sobra.
        from tienda_pos.db.seed import codigo_demo

        vista.agregar_por_codigo(codigo_demo(0))
        cobro = vista._tarjeta_de_cobro
        assert cobro.height() >= cobro.minimumSizeHint().height()

    def test_sin_espacio_la_lista_se_oculta_en_vez_de_encimarse(self, vista) -> None:
        vista.tarjeta_peso.resize(vista.tarjeta_peso.width(), 40)
        vista._ajustar_por_peso()
        assert vista.lista_peso.isHidden()

    def test_si_la_principal_no_contesta_queda_la_lista_que_habia(self, vista, monkeypatch) -> None:
        from tienda_pos.red.cliente import ServidorNoDisponible

        antes = self._filas(vista)

        def sin_red():
            raise ServidorNoDisponible("timed out")

        monkeypatch.setattr(vista._sesion, "productos_por_peso", sin_red)
        vista.cargar_por_peso()
        assert self._filas(vista) == antes
