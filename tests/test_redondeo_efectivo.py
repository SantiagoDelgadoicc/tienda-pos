"""Fase 30: en efectivo se cobra a la decena, como manda la Ley 20.956.

Lo pidió el cliente: las monedas de $1 y $5 ya no circulan, y lo que se vende por peso deja
totales como $2.797. De 1 a 5 se baja; de 6 a 9 se sube. Con tarjeta se cobra exacto.
"""

from __future__ import annotations

import os

import pytest

from tienda_pos.db.connection import transaccion
from tienda_pos.domain.models import MedioPago, Producto
from tienda_pos.repositories import productos as repo_productos
from tienda_pos.services import arqueo, reportes
from tienda_pos.services import venta as servicio_venta

from .conftest import abrir_cajas

CAJA = "Caja 1"


@pytest.mark.parametrize(
    ("total", "redondeo"),
    [
        (3420, 0),
        (3421, -1),
        (3423, -3),
        (3425, -5),  # el 5 baja: así lo dice la ley
        (3426, 4),
        (3429, 1),
        (0, 0),
        (5, -5),  # $5 en efectivo son $0
        (6, 4),
        (2797, 3),
    ],
)
def test_la_regla_de_la_ley(total, redondeo) -> None:
    assert servicio_venta.redondeo_efectivo(total) == redondeo
    assert (total + redondeo) % 10 == 0


@pytest.fixture
def jamon(conexion) -> Producto:
    producto = Producto(
        codigo_barras="2000010", nombre="Jamón pierna", precio_clp=7990, stock=2000, por_peso=True
    )
    with transaccion(conexion):
        return repo_productos.crear(conexion, producto)


@pytest.fixture
def cigarro(conexion) -> Producto:
    producto = Producto(
        codigo_barras="7801234000057", nombre="Cajetilla", precio_clp=4993, stock=50, es_cigarro=True
    )
    with transaccion(conexion):
        return repo_productos.crear(conexion, producto)


def _carrito(*agregados) -> servicio_venta.Carrito:
    carrito = servicio_venta.Carrito()
    for producto, gramos in agregados:
        carrito.agregar(producto, gramos=gramos)
    return carrito


class TestCarrito:
    def test_en_efectivo_el_total_va_a_la_decena(self, jamon) -> None:
        carrito = _carrito((jamon, 350))  # $2.797
        assert carrito.total_clp == 2797
        assert carrito.redondeo_clp(MedioPago.EFECTIVO) == 3
        assert carrito.total_con(MedioPago.EFECTIVO) == 2800

    @pytest.mark.parametrize("medio", [MedioPago.DEBITO, MedioPago.CREDITO, None])
    def test_con_tarjeta_se_cobra_exacto(self, jamon, medio) -> None:
        carrito = _carrito((jamon, 350))
        assert carrito.redondeo_clp(medio) == 0
        assert carrito.total_con(medio) == 2797

    def test_el_recargo_de_los_cigarros_no_se_redondea(self, cigarro) -> None:
        carrito = _carrito((cigarro, None))
        carrito.recargo_unitario_clp = 500
        assert carrito.total_con(MedioPago.DEBITO) == 4993 + 500
        assert carrito.total_con(MedioPago.EFECTIVO) == 4990


class TestCobro:
    def _cobrar(self, conexion, carrito, medio):
        return servicio_venta.cerrar_venta(conexion, carrito, caja=CAJA, medio_pago=medio)

    def test_la_venta_en_efectivo_guarda_el_total_redondeado(self, conexion, jamon) -> None:
        venta = self._cobrar(conexion, _carrito((jamon, 350)), MedioPago.EFECTIVO)
        assert (venta.subtotal_clp, venta.total_clp, venta.redondeo_clp) == (2797, 2800, 3)

    def test_hacia_abajo(self, conexion, jamon) -> None:
        venta = self._cobrar(conexion, _carrito((jamon, 1)), MedioPago.EFECTIVO)  # $8
        assert (venta.total_clp, venta.redondeo_clp) == (10, 2)
        venta = self._cobrar(conexion, _carrito((jamon, 500)), MedioPago.EFECTIVO)  # $3.995
        assert (venta.total_clp, venta.redondeo_clp) == (3990, -5)

    def test_con_debito_queda_exacto(self, conexion, jamon) -> None:
        venta = self._cobrar(conexion, _carrito((jamon, 350)), MedioPago.DEBITO)
        assert (venta.total_clp, venta.redondeo_clp) == (2797, 0)

    def test_el_total_que_vio_la_caja_es_el_que_se_cobra(self, conexion, jamon) -> None:
        carrito = _carrito((jamon, 350))
        mostrado = carrito.total_con(MedioPago.EFECTIVO)
        venta = self._cobrar(conexion, carrito, MedioPago.EFECTIVO)
        assert venta.total_clp == mostrado

    def test_el_arqueo_espera_lo_que_entro_al_cajon(self, conexion, admin, jamon) -> None:
        abrir_cajas(conexion, admin, CAJA)
        self._cobrar(conexion, _carrito((jamon, 350)), MedioPago.EFECTIVO)
        turno = arqueo.turno_abierto(conexion, CAJA, admin)
        assert turno.esperado_clp == 2800

    def test_el_cierre_suma_lo_cobrado(self, conexion, jamon) -> None:
        self._cobrar(conexion, _carrito((jamon, 350)), MedioPago.EFECTIVO)
        self._cobrar(conexion, _carrito((jamon, 350)), MedioPago.DEBITO)
        cierre = reportes.cierre_de_caja(conexion, None, CAJA)
        assert cierre.total_clp == 2800 + 2797


class TestPorLaRed:
    def test_la_secundaria_cobra_redondeado(self) -> None:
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
        try:
            with ServidorTienda(local, host="127.0.0.1", puerto=puerto):
                abrir_cajas(conexion, admin, "Caja 2")
                remota = SesionRemota("127.0.0.1", puerto, caja="Caja 2")
                jamon = remota.crear_producto(admin, "2000010", "Jamón", 7990, 2000, por_peso=True)
                carrito = _carrito((jamon, 350))
                venta = remota.cerrar_venta(carrito, admin, "intento-1", medio_pago=MedioPago.EFECTIVO)
                assert (venta.total_clp, venta.redondeo_clp) == (2800, 3)
        finally:
            conexion.close()


# ------------------------------------------------------------------------------- pantalla

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestPantalla:
    @pytest.fixture
    def vista(self, ventana, monkeypatch):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")
        from tienda_pos.db.seed import catalogo_demo

        jamon = next(p.codigo_barras for p in catalogo_demo() if p.nombre == "Jamón pierna")
        vista = ventana.vista_venta
        monkeypatch.setattr(vista, "pedir_gramos", lambda *a, **k: (350, None))
        vista.agregar_por_codigo(jamon)  # $2.797
        return vista

    def test_en_efectivo_se_ve_el_redondeo(self, vista) -> None:
        vista.elegir_medio_pago(MedioPago.EFECTIVO)
        assert vista.valor_total.text() == "$2.800"
        assert not vista.fila_recargo.isHidden()
        assert vista.etiqueta_recargo.text() == "REDONDEO"
        assert vista.valor_recargo.text() == "+$3"

    def test_con_debito_no_hay_redondeo(self, vista) -> None:
        vista.elegir_medio_pago(MedioPago.DEBITO)
        assert vista.valor_total.text() == "$2.797"
        assert vista.fila_recargo.isHidden()

    def test_el_vuelto_se_calcula_sobre_lo_redondeado(self, vista, monkeypatch) -> None:
        pedidos: list[int] = []
        monkeypatch.setattr(
            vista, "pedir_pago_efectivo", lambda total, recibido=None: pedidos.append(total) or (False, None)
        )
        vista.elegir_medio_pago(MedioPago.EFECTIVO)
        vista.cobrar()
        assert pedidos == [2800]
