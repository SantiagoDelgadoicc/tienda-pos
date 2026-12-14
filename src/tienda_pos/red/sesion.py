"""La `Sesion`: lo que la interfaz usa en lugar de una conexión a la base.

Antes, cada pantalla recibía un `sqlite3.Connection` y llamaba a `services/` con él. Eso ata
la interfaz a que los datos estén en el mismo proceso, que es exactamente lo que `D-015`
rompe. Una `Sesion` es la misma lista de operaciones sin decir dónde se ejecutan:

- `SesionLocal` las ejecuta aquí mismo, contra su propia conexión. Es lo que hace la caja
  principal, que además es el servidor, y lo que hace una instalación de un solo PC.
- `SesionRemota` (en `cliente.py`) las manda por la red al servidor.

La interfaz no distingue entre las dos, y ese es el objetivo: `ui/` no sabe si hay red.

**Este módulo no importa Qt.** La regla de capas de `CLAUDE.md` sigue en pie: la nueva capa es
`ui → red → services → repositories → db`.
"""

from __future__ import annotations

import functools
import sqlite3
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import date
from typing import Any, TypeVar

from ..domain.models import (
    Categoria,
    CierreCaja,
    CodigoNoEncontrado,
    MedioPago,
    MovimientoEfectivo,
    Producto,
    Proveedor,
    Rol,
    TipoMovimiento,
    TurnoCaja,
    Usuario,
    Venta,
)
from ..services import arqueo, auth, catalogo, reportes
from ..services import venta as servicio_venta
from ..services.venta import Carrito


class Sesion(ABC):
    """Las 26 operaciones que la interfaz necesita. Nada más.

    Es deliberadamente corta: cada método que se añada aquí es un método que habrá que
    implementar dos veces y hacer viajar por la red. Si algo se puede calcular en la caja con
    los datos que ya tiene, se calcula en la caja.
    """

    #: Nombre de esta caja, con el que firma sus ventas (fase 16). Lo fija quien construye la
    #: sesión, desde `red.json`: ninguna pantalla tiene que saber de cajas.
    _caja: str | None = None

    @property
    def caja(self) -> str | None:
        return self._caja

    # ------------------------------------------------------------------ estado

    @abstractmethod
    def esta_conectada(self) -> bool:
        """Si la sesión puede atender operaciones ahora mismo."""

    @abstractmethod
    def descripcion(self) -> str:
        """Texto corto para la barra de estado: dónde vive la base de datos."""

    # ------------------------------------------------------------------ catálogo

    @abstractmethod
    def consultar_por_codigo(self, codigo: str, registrar_faltante: bool = True) -> Producto: ...

    @abstractmethod
    def buscar_por_nombre(self, texto: str) -> list[Producto]: ...

    @abstractmethod
    def listar_productos(self, incluir_inactivos: bool = False) -> list[Producto]: ...

    @abstractmethod
    def productos_por_peso(self) -> list[Producto]: ...

    @abstractmethod
    def listar_categorias(self) -> list[Categoria]: ...

    @abstractmethod
    def crear_categoria(self, usuario: Usuario | None, nombre: str) -> Categoria: ...

    @abstractmethod
    def renombrar_categoria(self, usuario: Usuario | None, categoria_id: int, nombre: str) -> None: ...

    @abstractmethod
    def eliminar_categoria(self, usuario: Usuario | None, categoria_id: int) -> None: ...

    @abstractmethod
    def asignar_categoria(self, usuario: Usuario | None, producto_ids: list[int], categoria_id: int | None) -> None: ...

    @abstractmethod
    def listar_proveedores(self) -> list[Proveedor]: ...

    @abstractmethod
    def crear_proveedor(
        self,
        usuario: Usuario | None,
        nombre: str,
        telefono: str = "",
        contacto: str = "",
        correo: str = "",
        descripcion: str = "",
    ) -> Proveedor: ...

    @abstractmethod
    def editar_proveedor(
        self,
        usuario: Usuario | None,
        proveedor_id: int,
        nombre: str,
        telefono: str = "",
        contacto: str = "",
        correo: str = "",
        descripcion: str = "",
    ) -> None: ...

    @abstractmethod
    def eliminar_proveedor(self, usuario: Usuario | None, proveedor_id: int) -> None: ...

    @abstractmethod
    def vinculos_de_proveedores(self) -> list[tuple[int, int]]: ...

    @abstractmethod
    def fijar_proveedores_de(
        self, usuario: Usuario | None, producto_id: int, proveedor_ids: list[int]
    ) -> None: ...

    @abstractmethod
    def fijar_productos_de_proveedor(
        self, usuario: Usuario | None, proveedor_id: int, producto_ids: list[int]
    ) -> None: ...

    @abstractmethod
    def vincular_proveedor(
        self, usuario: Usuario | None, producto_ids: list[int], proveedor_id: int, quitar: bool = False
    ) -> None: ...

    @abstractmethod
    def stock_minimo(self) -> int: ...

    @abstractmethod
    def fijar_stock_minimo(self, usuario: Usuario | None, minimo: int) -> None: ...

    @abstractmethod
    def productos_para_reponer(self) -> list[Producto]: ...

    @abstractmethod
    def fijar_stock_minimo_de(
        self, usuario: Usuario | None, producto_ids: list[int], minimo: int | None
    ) -> None: ...

    @abstractmethod
    def crear_producto(
        self,
        usuario: Usuario | None,
        codigo: str,
        nombre: str,
        precio_clp: int,
        stock: int,
        por_peso: bool = False,
        es_cigarro: bool = False,
        reactivar: bool = False,
    ) -> Producto: ...

    @abstractmethod
    def actualizar_producto(
        self,
        usuario: Usuario | None,
        producto_id: int,
        codigo: str,
        nombre: str,
        precio_clp: int,
        stock: int | None,
        por_peso: bool | None = None,
        es_cigarro: bool | None = None,
    ) -> Producto: ...

    @abstractmethod
    def desactivar_producto(self, usuario: Usuario | None, producto_id: int) -> None: ...

    @abstractmethod
    def codigos_pendientes(self, usuario: Usuario | None) -> list[CodigoNoEncontrado]: ...

    @abstractmethod
    def recargo_cigarro(self) -> int:
        """Lo que se suma por cajetilla de cigarros pagada con tarjeta (fase 26, D-040)."""

    @abstractmethod
    def fijar_recargo_cigarro(self, admin: Usuario | None, monto_clp: int) -> None: ...

    # ------------------------------------------------------------------ venta

    @abstractmethod
    def cerrar_venta(
        self,
        carrito: Carrito,
        usuario: Usuario | None,
        intento_id: str | None = None,
        *,
        medio_pago: MedioPago | None = MedioPago.EFECTIVO,
    ) -> Venta: ...

    # ------------------------------------------------------------------ acceso

    @abstractmethod
    def listar_usuarios(self) -> list[Usuario]: ...

    @abstractmethod
    def autenticar(self, nombre: str, pin: str) -> Usuario: ...

    # ------------------------------------------------------------------ usuarios
    #
    # Las que devuelven un PIN lo hacen **en claro y una sola vez**, para que la pantalla lo
    # muestre. Viaja por la red local igual que el PIN de `autenticar`: ni más ni menos
    # protegido que lo que ya había (D-007, D-015). Crear el primer administrador y rescatarlo
    # **no están aquí a propósito**: no deben poder pedirse por la red.

    @abstractmethod
    def listar_para_administrar(
        self, admin: Usuario | None, incluir_inactivos: bool = False
    ) -> list[Usuario]: ...

    @abstractmethod
    def alta_usuario(
        self, admin: Usuario | None, nombre: str, rol: Rol
    ) -> tuple[Usuario, str]: ...

    @abstractmethod
    def reiniciar_pin(self, admin: Usuario | None, usuario_id: int) -> str: ...

    @abstractmethod
    def desactivar_usuario(self, admin: Usuario | None, usuario_id: int) -> None: ...

    @abstractmethod
    def reactivar_usuario(self, admin: Usuario | None, usuario_id: int) -> str: ...

    # ------------------------------------------------------------------ reportes

    @abstractmethod
    def resumen_del_dia(self, dia: date | None = None) -> dict[str, int]: ...

    @abstractmethod
    def ventas_del_dia(self, dia: date | None = None) -> list[Venta]: ...

    @abstractmethod
    def cierre_de_caja(self, dia: date | None, caja: str | None) -> CierreCaja:
        """El cierre de una caja. `caja` None: las ventas anteriores a registrar la caja."""

    # ------------------------------------------------------------------ arqueo (fase 19)
    #
    # Todas actúan sobre **esta** caja, salvo cerrar un turno por su número, que un
    # administrador puede hacer con la caja de otro PC. Las reglas contra el robo —retiro solo
    # con administrador, conteo a ciegas— están en `services/arqueo.py`, no aquí ni en la
    # pantalla: esta sesión puede ser el servidor atendiendo a la otra caja.

    @abstractmethod
    def turno_abierto(self, usuario: Usuario | None) -> TurnoCaja | None:
        """El turno abierto de esta caja, o None si está cerrada."""

    @abstractmethod
    def abrir_turno(
        self, usuario: Usuario | None, apertura_clp: int, intento_id: str | None = None
    ) -> TurnoCaja: ...

    @abstractmethod
    def registrar_movimiento(
        self,
        usuario: Usuario | None,
        tipo: TipoMovimiento,
        monto_clp: int,
        motivo: str = "",
        intento_id: str | None = None,
    ) -> MovimientoEfectivo: ...

    @abstractmethod
    def cerrar_turno(
        self, usuario: Usuario | None, turno_id: int, contado_clp: int, nota: str | None = None
    ) -> TurnoCaja: ...

    @abstractmethod
    def turnos_recientes(self, admin: Usuario | None) -> list[TurnoCaja]: ...

    @abstractmethod
    def monto_sugerido(self) -> int | None: ...

    @abstractmethod
    def fijar_monto_sugerido(self, admin: Usuario | None, monto_clp: int | None) -> None: ...


_R = TypeVar("_R")

#: Centinela de `SesionLocal.cerrar_venta`: "la caja es la de esta sesión". No sirve None para
#: eso, porque None es un valor legítimo —una petición que no dijo de qué caja venía— y en ese
#: caso la venta tiene que quedar sin caja, no con la del servidor.
_DE_ESTA_CAJA: Any = object()


def _serializado(metodo: Callable[..., _R]) -> Callable[..., _R]:
    """Toma el cerrojo de la sesión durante toda la operación.

    Hace falta porque en modo servidor hay **dos hilos** tocando la misma conexión: el de la
    interfaz de la caja principal y el que atiende a la caja secundaria. SQLite prohíbe usar
    una conexión desde varios hilos justamente para evitar ese desastre, y `conectar` solo
    levanta esa prohibición si alguien garantiza el turno. Este cerrojo es esa garantía.

    El coste es nulo en la práctica: cada operación dura milisegundos y como mucho hay dos
    cajas. Y el cerrojo abarca la operación entera, transacción incluida, de modo que nadie
    puede colarse entre el `BEGIN` y el `COMMIT`.
    """

    @functools.wraps(metodo)
    def envoltorio(self: SesionLocal, *args: Any, **kwargs: Any) -> _R:
        with self._cerrojo:
            return metodo(self, *args, **kwargs)

    return envoltorio


class SesionLocal(Sesion):
    """Ejecuta las operaciones en este mismo proceso, contra su propia conexión.

    Es lo que usa la caja principal —que es también el servidor— y cualquier instalación de un
    solo PC. No hay red de por medio, así que no hay tiempos límite ni estado de conexión que
    valga: siempre está conectada.
    """

    def __init__(self, conexion: sqlite3.Connection, caja: str | None = None) -> None:
        self._conexion = conexion
        self._caja = caja
        # Reentrante porque una operación puede llamar a otra de la misma sesión.
        self._cerrojo = threading.RLock()

    @property
    def conexion(self) -> sqlite3.Connection:
        """La conexión subyacente.

        La exponen el servidor y las pruebas. La interfaz **no debería usarla**: si una
        pantalla la necesita, es que falta una operación en `Sesion`.
        """
        return self._conexion

    def esta_conectada(self) -> bool:
        return True

    def descripcion(self) -> str:
        return "Base de datos local"

    # ------------------------------------------------------------------ catálogo

    @_serializado
    def consultar_por_codigo(self, codigo: str, registrar_faltante: bool = True) -> Producto:
        return catalogo.consultar_por_codigo(self._conexion, codigo, registrar_faltante)

    @_serializado
    def buscar_por_nombre(self, texto: str) -> list[Producto]:
        return catalogo.buscar_por_nombre(self._conexion, texto)

    @_serializado
    def listar_productos(self, incluir_inactivos: bool = False) -> list[Producto]:
        return catalogo.listar(self._conexion, incluir_inactivos=incluir_inactivos)

    @_serializado
    def productos_por_peso(self) -> list[Producto]:
        return catalogo.productos_por_peso(self._conexion)

    @_serializado
    def listar_categorias(self) -> list[Categoria]:
        return catalogo.listar_categorias(self._conexion)

    @_serializado
    def crear_categoria(self, usuario: Usuario | None, nombre: str) -> Categoria:
        return catalogo.crear_categoria(self._conexion, usuario, nombre)

    @_serializado
    def renombrar_categoria(self, usuario: Usuario | None, categoria_id: int, nombre: str) -> None:
        return catalogo.renombrar_categoria(self._conexion, usuario, categoria_id, nombre)

    @_serializado
    def eliminar_categoria(self, usuario: Usuario | None, categoria_id: int) -> None:
        return catalogo.eliminar_categoria(self._conexion, usuario, categoria_id)

    @_serializado
    def asignar_categoria(self, usuario: Usuario | None, producto_ids: list[int], categoria_id: int | None) -> None:
        return catalogo.asignar_categoria(self._conexion, usuario, producto_ids, categoria_id)

    @_serializado
    def listar_proveedores(self) -> list[Proveedor]:
        return catalogo.listar_proveedores(self._conexion)

    @_serializado
    def crear_proveedor(
        self,
        usuario: Usuario | None,
        nombre: str,
        telefono: str = "",
        contacto: str = "",
        correo: str = "",
        descripcion: str = "",
    ) -> Proveedor:
        return catalogo.crear_proveedor(
            self._conexion, usuario, nombre, telefono, contacto, correo, descripcion
        )

    @_serializado
    def editar_proveedor(
        self,
        usuario: Usuario | None,
        proveedor_id: int,
        nombre: str,
        telefono: str = "",
        contacto: str = "",
        correo: str = "",
        descripcion: str = "",
    ) -> None:
        return catalogo.editar_proveedor(
            self._conexion, usuario, proveedor_id, nombre, telefono, contacto, correo, descripcion
        )

    @_serializado
    def eliminar_proveedor(self, usuario: Usuario | None, proveedor_id: int) -> None:
        return catalogo.eliminar_proveedor(self._conexion, usuario, proveedor_id)

    @_serializado
    def vinculos_de_proveedores(self) -> list[tuple[int, int]]:
        return catalogo.vinculos_de_proveedores(self._conexion)

    @_serializado
    def fijar_proveedores_de(
        self, usuario: Usuario | None, producto_id: int, proveedor_ids: list[int]
    ) -> None:
        return catalogo.fijar_proveedores_de(self._conexion, usuario, producto_id, proveedor_ids)

    @_serializado
    def fijar_productos_de_proveedor(
        self, usuario: Usuario | None, proveedor_id: int, producto_ids: list[int]
    ) -> None:
        return catalogo.fijar_productos_de_proveedor(
            self._conexion, usuario, proveedor_id, producto_ids
        )

    @_serializado
    def vincular_proveedor(
        self, usuario: Usuario | None, producto_ids: list[int], proveedor_id: int, quitar: bool = False
    ) -> None:
        return catalogo.vincular_proveedor(self._conexion, usuario, producto_ids, proveedor_id, quitar)

    @_serializado
    def stock_minimo(self) -> int:
        return catalogo.stock_minimo(self._conexion)

    @_serializado
    def fijar_stock_minimo(self, usuario: Usuario | None, minimo: int) -> None:
        return catalogo.fijar_stock_minimo(self._conexion, usuario, minimo)

    @_serializado
    def productos_para_reponer(self) -> list[Producto]:
        return catalogo.productos_para_reponer(self._conexion)

    @_serializado
    def fijar_stock_minimo_de(
        self, usuario: Usuario | None, producto_ids: list[int], minimo: int | None
    ) -> None:
        return catalogo.fijar_stock_minimo_de(self._conexion, usuario, producto_ids, minimo)

    @_serializado
    def crear_producto(
        self,
        usuario: Usuario | None,
        codigo: str,
        nombre: str,
        precio_clp: int,
        stock: int,
        por_peso: bool = False,
        es_cigarro: bool = False,
        reactivar: bool = False,
    ) -> Producto:
        return catalogo.crear_producto(
            self._conexion,
            usuario,
            codigo,
            nombre,
            precio_clp,
            stock,
            por_peso,
            es_cigarro,
            reactivar=reactivar,
        )

    @_serializado
    def actualizar_producto(
        self,
        usuario: Usuario | None,
        producto_id: int,
        codigo: str,
        nombre: str,
        precio_clp: int,
        stock: int | None,
        por_peso: bool | None = None,
        es_cigarro: bool | None = None,
    ) -> Producto:
        return catalogo.actualizar_producto(
            self._conexion,
            usuario,
            producto_id,
            codigo,
            nombre,
            precio_clp,
            stock,
            por_peso,
            es_cigarro,
        )

    @_serializado
    def desactivar_producto(self, usuario: Usuario | None, producto_id: int) -> None:
        catalogo.desactivar_producto(self._conexion, usuario, producto_id)

    @_serializado
    def codigos_pendientes(self, usuario: Usuario | None) -> list[CodigoNoEncontrado]:
        return catalogo.codigos_pendientes(self._conexion, usuario)

    @_serializado
    def recargo_cigarro(self) -> int:
        return catalogo.recargo_cigarro(self._conexion)

    @_serializado
    def fijar_recargo_cigarro(self, admin: Usuario | None, monto_clp: int) -> None:
        catalogo.fijar_recargo_cigarro(self._conexion, admin, monto_clp)

    # ------------------------------------------------------------------ venta

    @_serializado
    def cerrar_venta(
        self,
        carrito: Carrito,
        usuario: Usuario | None,
        intento_id: str | None = None,
        *,
        medio_pago: MedioPago | None = MedioPago.EFECTIVO,
        caja: str | None = _DE_ESTA_CAJA,
    ) -> Venta:
        """Cobra. Sin `caja`, la venta lleva la de esta sesión; con ella, la que se diga.

        El segundo caso es el del servidor atendiendo a la caja secundaria: la venta la escribe
        este proceso, pero la hizo la otra caja, y es su nombre el que tiene que quedar.
        """
        caja_de_la_venta = self._caja if caja is _DE_ESTA_CAJA else caja
        return servicio_venta.cerrar_venta(
            self._conexion,
            carrito,
            usuario,
            intento_id,
            caja=caja_de_la_venta,
            medio_pago=medio_pago,
            # Aquí, en la sesión, y no en el botón: así tampoco cobra con la caja cerrada la
            # caja secundaria, cuyo cobro también pasa por aquí, en el servidor (D-036).
            exigir_turno=True,
        )

    # ------------------------------------------------------------------ acceso

    @_serializado
    def listar_usuarios(self) -> list[Usuario]:
        return auth.listar_usuarios(self._conexion)

    @_serializado
    def autenticar(self, nombre: str, pin: str) -> Usuario:
        return auth.autenticar(self._conexion, nombre, pin)

    # ------------------------------------------------------------------ usuarios

    @_serializado
    def listar_para_administrar(
        self, admin: Usuario | None, incluir_inactivos: bool = False
    ) -> list[Usuario]:
        return auth.listar_para_administrar(self._conexion, admin, incluir_inactivos)

    @_serializado
    def alta_usuario(self, admin: Usuario | None, nombre: str, rol: Rol) -> tuple[Usuario, str]:
        return auth.alta_usuario(self._conexion, admin, nombre, rol)

    @_serializado
    def reiniciar_pin(self, admin: Usuario | None, usuario_id: int) -> str:
        return auth.reiniciar_pin(self._conexion, admin, usuario_id)

    @_serializado
    def desactivar_usuario(self, admin: Usuario | None, usuario_id: int) -> None:
        auth.desactivar_usuario(self._conexion, admin, usuario_id)

    @_serializado
    def reactivar_usuario(self, admin: Usuario | None, usuario_id: int) -> str:
        return auth.reactivar_usuario(self._conexion, admin, usuario_id)

    # ------------------------------------------------------------------ reportes

    @_serializado
    def resumen_del_dia(self, dia: date | None = None) -> dict[str, int]:
        return reportes.resumen_del_dia(self._conexion, dia)

    @_serializado
    def ventas_del_dia(self, dia: date | None = None) -> list[Venta]:
        return reportes.ventas_del_dia(self._conexion, dia)

    @_serializado
    def cierre_de_caja(self, dia: date | None, caja: str | None) -> CierreCaja:
        return reportes.cierre_de_caja(self._conexion, dia, caja)

    # ------------------------------------------------------------------ arqueo

    def _caja_de(self, caja: Any) -> str | None:
        return self._caja if caja is _DE_ESTA_CAJA else caja

    @_serializado
    def turno_abierto(
        self, usuario: Usuario | None, *, caja: str | None = _DE_ESTA_CAJA
    ) -> TurnoCaja | None:
        return arqueo.turno_abierto(self._conexion, self._caja_de(caja), usuario)

    @_serializado
    def abrir_turno(
        self,
        usuario: Usuario | None,
        apertura_clp: int,
        intento_id: str | None = None,
        *,
        caja: str | None = _DE_ESTA_CAJA,
    ) -> TurnoCaja:
        return arqueo.abrir_turno(
            self._conexion, self._caja_de(caja), usuario, apertura_clp, intento_id
        )

    @_serializado
    def registrar_movimiento(
        self,
        usuario: Usuario | None,
        tipo: TipoMovimiento,
        monto_clp: int,
        motivo: str = "",
        intento_id: str | None = None,
        *,
        caja: str | None = _DE_ESTA_CAJA,
    ) -> MovimientoEfectivo:
        return arqueo.registrar_movimiento(
            self._conexion, self._caja_de(caja), usuario, tipo, monto_clp, motivo, intento_id
        )

    @_serializado
    def cerrar_turno(
        self,
        usuario: Usuario | None,
        turno_id: int,
        contado_clp: int,
        nota: str | None = None,
        *,
        caja: str | None = _DE_ESTA_CAJA,
    ) -> TurnoCaja:
        return arqueo.cerrar_turno(
            self._conexion, self._caja_de(caja), usuario, turno_id, contado_clp, nota
        )

    @_serializado
    def turnos_recientes(self, admin: Usuario | None) -> list[TurnoCaja]:
        return arqueo.turnos_recientes(self._conexion, admin)

    @_serializado
    def monto_sugerido(self) -> int | None:
        return arqueo.monto_sugerido(self._conexion)

    @_serializado
    def fijar_monto_sugerido(self, admin: Usuario | None, monto_clp: int | None) -> None:
        arqueo.fijar_monto_sugerido(self._conexion, admin, monto_clp)
