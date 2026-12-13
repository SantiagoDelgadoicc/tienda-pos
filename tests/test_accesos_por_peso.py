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
        ventana.mostrar_venta()
        vista.cargar_por_peso()
        return vista

    @staticmethod
    def _nombres_visibles(vista) -> list[str]:
        return [p.nombre for p, boton in vista._por_peso if not boton.isHidden()]

    def test_con_productos_por_peso_se_ve_el_buscador(self, vista) -> None:
        assert not vista.tarjeta_peso.isHidden()
        assert {"Jamón pierna", "Pan batido"} <= set(self._nombres_visibles(vista))

    def test_sin_productos_por_peso_no_se_ve(self, vista, monkeypatch) -> None:
        monkeypatch.setattr(vista._sesion, "productos_por_peso", lambda: [])
        vista.cargar_por_peso()
        assert vista.tarjeta_peso.isHidden()

    def test_filtra_sin_tildes_ni_mayusculas(self, vista) -> None:
        vista.campo_peso.setText("JAMON")
        assert self._nombres_visibles(vista) == ["Jamón pierna"]

    def test_varias_palabras_en_cualquier_orden(self, vista) -> None:
        vista.campo_peso.setText("pierna jam")
        assert self._nombres_visibles(vista) == ["Jamón pierna"]

    def test_si_nada_coincide_lo_dice(self, vista) -> None:
        vista.campo_peso.setText("zzz")
        assert self._nombres_visibles(vista) == []
        assert not vista.sin_coincidencias_peso.isHidden()

    def test_un_toque_en_un_cuadrado_lo_pesa_y_lo_agrega(self, vista) -> None:
        vista.campo_peso.setText("pan")
        vista.abrir_lista_peso()
        boton = next(b for p, b in vista._por_peso if p.nombre == "Pan batido")
        boton.click()
        assert vista.pedidos == ["Pan batido"]
        assert [linea.nombre for linea in vista.carrito.lineas] == ["Pan batido"]
        assert vista.campo_peso.text() == ""
        assert vista._lista_peso.isHidden()

    def test_enter_agrega_el_primero_que_coincide(self, vista) -> None:
        vista.campo_peso.setText("jamon")
        vista.campo_peso.returnPressed.emit()
        assert vista.pedidos == ["Jamón pierna"]

    def test_escape_cierra_y_vuelve_al_escaneo(self, vista) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        vista.campo_peso.setFocus()
        vista.abrir_lista_peso()
        vista.campo_peso.setText("pan")
        QTest.keyClick(vista.campo_peso, Qt.Key.Key_Escape)
        assert vista._lista_peso.isHidden()
        assert vista.campo_peso.text() == ""

    def test_los_cuadrados_no_le_quitan_el_foco_a_la_pistola(self, vista) -> None:
        from PySide6.QtCore import Qt

        assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for _, b in vista._por_peso)

    def test_la_lista_no_tapa_la_columna_del_cobro(self, vista) -> None:
        vista.abrir_lista_peso()
        lista = vista._lista_peso.geometry()
        columna = vista.tarjeta_peso.mapTo(vista, vista.tarjeta_peso.rect().topLeft())
        assert lista.right() < columna.x()

    def test_si_la_principal_no_contesta_se_quedan_los_que_habia(self, vista, monkeypatch) -> None:
        from tienda_pos.red.cliente import ServidorNoDisponible

        antes = self._nombres_visibles(vista)

        def sin_red():
            raise ServidorNoDisponible("timed out")

        monkeypatch.setattr(vista._sesion, "productos_por_peso", sin_red)
        vista.cargar_por_peso()
        assert self._nombres_visibles(vista) == antes
