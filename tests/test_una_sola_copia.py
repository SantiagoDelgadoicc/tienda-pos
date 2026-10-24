"""Fase 28: el programa no se abre dos veces en el mismo equipo.

El 2026-10-21, como el 2026-09-26, quedaron dos programas abiertos en el PC 1: el segundo no
pudo abrir el puerto y la caja 2 se quedó sin servicio. Ahora el segundo avisa y se cierra.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6", reason="La interfaz requiere PySide6")

from tienda_pos import app as modulo_app  # noqa: E402


@pytest.fixture
def datos(tmp_path, monkeypatch):
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    monkeypatch.setenv("TIENDA_POS_HOME", str(carpeta))
    return carpeta


def _otro_proceso_con_el_candado(datos, espera: str):
    """Arranca otro proceso de Python que toma el candado y espera a que se lo pidan soltar.

    Hace falta otro proceso de verdad: es lo que pasa en la tienda, y `QLockFile` distingue
    un candado de un proceso vivo de uno abandonado mirando el proceso.
    """
    codigo = textwrap.dedent(
        f"""
        import sys
        from tienda_pos import app
        candado = app.tomar_candado()
        print("tomado" if candado else "ocupado", flush=True)
        sys.stdin.readline()
        {espera}
        """
    )
    src = str(Path(modulo_app.__file__).resolve().parents[1])
    entorno = dict(
        os.environ,
        TIENDA_POS_HOME=str(datos),
        QT_QPA_PLATFORM="offscreen",
        PYTHONPATH=os.pathsep.join(filter(None, [src, os.environ.get("PYTHONPATH")])),
    )
    proceso = subprocess.Popen(
        [sys.executable, "-c", codigo],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=entorno,
    )
    assert proceso.stdout.readline().strip() == "tomado"
    return proceso


class TestCandado:
    def test_con_el_programa_abierto_no_se_toma_otra_vez(self, datos) -> None:
        otro = _otro_proceso_con_el_candado(datos, "candado.unlock()")
        try:
            assert modulo_app.tomar_candado() is None
        finally:
            otro.communicate("\n", timeout=30)
        # Cerrado el primero, el siguiente sí abre.
        candado = modulo_app.tomar_candado()
        assert candado is not None
        candado.unlock()

    def test_un_programa_que_se_cerro_de_golpe_no_deja_el_candado_puesto(self, datos) -> None:
        # Como un corte de luz: el proceso muere sin soltar el candado.
        otro = _otro_proceso_con_el_candado(datos, "import os; os._exit(0)")
        otro.communicate("\n", timeout=30)
        assert (datos / modulo_app.ARCHIVO_CANDADO).exists()
        candado = modulo_app.tomar_candado()
        assert candado is not None
        candado.unlock()


class TestAlAbrir:
    def test_la_segunda_copia_avisa_y_se_cierra(self, datos, monkeypatch) -> None:
        otro = _otro_proceso_con_el_candado(datos, "candado.unlock()")
        avisos: list[str] = []
        abiertas: list[str] = []
        monkeypatch.setattr(
            modulo_app.QMessageBox, "information", lambda _p, _t, texto: avisos.append(texto)
        )
        monkeypatch.setattr(modulo_app, "_ejecutar_con_base_local", lambda *a: abiertas.append("x"))
        monkeypatch.setattr(modulo_app, "_ejecutar_como_caja", lambda *a: abiertas.append("x"))
        try:
            assert modulo_app.ejecutar() == 0
        finally:
            otro.communicate("\n", timeout=30)
        assert abiertas == []
        assert "ya está abierto" in avisos[0]

    def test_la_primera_suelta_el_candado_al_cerrarse(self, datos, monkeypatch) -> None:
        monkeypatch.setattr(modulo_app, "_ejecutar_con_base_local", lambda *a: 0)
        assert modulo_app.ejecutar() == 0
        candado = modulo_app.tomar_candado()
        assert candado is not None
        candado.unlock()

    def test_el_rescate_de_administrador_se_niega_con_el_programa_abierto(
        self, datos, monkeypatch
    ) -> None:
        otro = _otro_proceso_con_el_candado(datos, "candado.unlock()")
        avisos: list[str] = []
        monkeypatch.setattr(
            modulo_app.QMessageBox, "warning", lambda _p, _t, texto: avisos.append(texto)
        )
        try:
            assert modulo_app.reiniciar_admin() == 1
        finally:
            otro.communicate("\n", timeout=30)
        assert "Ciérrelo" in avisos[0]
        assert not any(datos.glob("*.db"))
