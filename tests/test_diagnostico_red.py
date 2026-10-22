"""Fase 28: la caja secundaria dice cuándo la falta de conexión es culpa de este equipo.

El 2026-10-21 el PC 2 tenía `169.254.187.210` en el cable y el aviso mandaba a revisar la
caja principal, que estaba bien.
"""

from __future__ import annotations

import pytest

from tienda_pos.red import diagnostico

PRINCIPAL = "192.168.50.1"
WIFI = "192.168.1.88"


class TestMotivoLocal:
    def test_lo_de_la_tienda_el_2026_10_21(self) -> None:
        motivo = diagnostico.motivo_local(PRINCIPAL, ["169.254.187.210", WIFI])
        assert motivo is not None
        assert "169.254.187.210" in motivo
        assert "192.168.50.x" in motivo
        assert "no en la caja principal" in motivo

    def test_con_su_direccion_del_cable_no_acusa_a_este_equipo(self) -> None:
        assert diagnostico.motivo_local(PRINCIPAL, ["192.168.50.2", WIFI]) is None

    def test_sin_ninguna_direccion_en_la_red_tambien_es_de_este_equipo(self) -> None:
        # Cable suelto: la tarjeta desconectada ni siquiera aparece.
        motivo = diagnostico.motivo_local(PRINCIPAL, [WIFI])
        assert motivo is not None and "cable" in motivo and "169.254" not in motivo

    @pytest.mark.parametrize("locales", [[], ["no es una ip"]])
    def test_sin_datos_no_acusa_a_nadie(self, locales) -> None:
        assert diagnostico.motivo_local(PRINCIPAL, locales) is None

    @pytest.mark.parametrize("servidor", ["caja-principal", "", "127.0.0.1"])
    def test_sin_numero_o_en_este_mismo_equipo_no_opina(self, servidor) -> None:
        assert diagnostico.motivo_local(servidor, ["169.254.1.1"]) is None

    def test_plan_b_por_wifi(self) -> None:
        # Con PLAN-B-WIFI la principal está en la red del router, y la caja también.
        assert diagnostico.motivo_local("192.168.1.87", [WIFI, "169.254.3.4"]) is None


class TestDireccionesLocales:
    def test_devuelve_direcciones_ipv4_sin_repetir(self) -> None:
        locales = diagnostico.direcciones_locales()
        assert len(locales) == len(set(locales))
        assert all(d.count(".") == 3 for d in locales)

    def test_si_el_sistema_falla_devuelve_vacio(self, monkeypatch) -> None:
        def falla(*_a, **_k):
            raise OSError("sin red")

        monkeypatch.setattr(diagnostico.socket, "getaddrinfo", falla)
        assert diagnostico.direcciones_locales() == []


class TestAvisoAlArrancar:
    """El aviso de la caja secundaria lleva el diagnóstico cuando la culpa es de este equipo."""

    @pytest.fixture
    def avisos(self, monkeypatch):
        pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")
        from PySide6.QtWidgets import QMessageBox

        from tienda_pos import app
        from tienda_pos.red.cliente import ServidorNoDisponible

        class SinPrincipal:
            def comprobar_compatibilidad(self) -> None:
                raise ServidorNoDisponible("timed out")

        textos: list[str] = []

        def avisar(_padre, _titulo, texto, *_a, **_k):
            textos.append(texto)
            return QMessageBox.StandardButton.Cancel

        monkeypatch.setattr(app, "_esperar_al_servidor", lambda *_a: False)
        monkeypatch.setattr(app.QMessageBox, "warning", avisar)
        red = app.config_red.ConfiguracionRed(
            modo=app.Modo.CAJA, servidor_host=PRINCIPAL, nombre_caja="Caja 2"
        )
        return lambda: (app._conectar_reintentando(SinPrincipal(), red), textos)

    def test_sin_direccion_del_cable_lo_dice(self, avisos, monkeypatch) -> None:
        monkeypatch.setattr(
            diagnostico, "direcciones_locales", lambda: ["169.254.187.210", WIFI]
        )
        conectada, (texto,) = avisos()
        assert not conectada
        assert "perdió su dirección del cable" in texto
        assert "PROTEGER-RED.bat" in texto

    def test_con_la_red_bien_manda_a_mirar_la_principal(self, avisos, monkeypatch) -> None:
        monkeypatch.setattr(diagnostico, "direcciones_locales", lambda: ["192.168.50.2", WIFI])
        _, (texto,) = avisos()
        assert "programa esté abierto en la caja principal" in texto
        assert "PROTEGER-RED" not in texto
