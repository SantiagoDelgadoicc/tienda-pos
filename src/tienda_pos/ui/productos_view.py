"""Administración del catálogo: alta, edición y baja de productos.

Abierta a cualquier empleado con sesión desde D-038, que lo pidió el cliente. La comprobación
de permisos no vive aquí sino en la capa de servicios: ocultar un botón no es control de acceso.
"""

from __future__ import annotations

from collections.abc import Callable


from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..domain.errors import ErrorDominio, ProductoDeBaja, ProductoNoEncontrado
from ..domain.models import Categoria, Producto, Proveedor, Usuario
from ..red.sesion import Sesion
from ..utils.money import formatear_clp, formatear_peso, parsear_clp
from . import dialogos, movimiento, tablas
from .widgets.desplegable import Desplegable
from .proveedores_dialogo import DialogoElegirProveedores, DialogoProveedores, nombres_de

_COLUMNAS = ("Código de barras", "Producto", "Precio", "Stock", "Categoría", "Proveedores")
COL_CATEGORIA = 4
COL_PROVEEDORES = 5
#: Cuántas letras de los proveedores caben en su columna antes de acortarlos.
_LARGO_PROVEEDORES = 30

#: En los selectores de categoría, la opción de no tener ninguna (fase 32).
SIN_CATEGORIA = "(Sin categoría)"
#: En el filtro de la lista: todas, o solo las que no tienen.
TODAS_LAS_CATEGORIAS = "Todas las categorías"


class DialogoProducto(QDialog):
    """Formulario de alta y edición de un producto."""

    def __init__(
        self,
        padre: QWidget | None = None,
        producto: Producto | None = None,
        categorias: list[Categoria] | None = None,
        minimo_general: int = 5,
        proveedores: list[Proveedor] | None = None,
        proveedor_ids: list[int] | None = None,
        crear_proveedor: Callable[[str], Proveedor | None] | None = None,
    ) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self._proveedores = list(proveedores or [])
        self._proveedores_al_abrir = list(proveedor_ids or [])
        self._proveedores_elegidos = list(self._proveedores_al_abrir)
        self._crear_proveedor = crear_proveedor
        self._producto = producto
        self.setWindowTitle("Editar producto" if producto else "Nuevo producto")
        self.setMinimumWidth(430)

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(8)

        columna.addWidget(QLabel("Código de barras"))
        self.campo_codigo = QLineEdit(producto.codigo_barras if producto else "")
        self.campo_codigo.setPlaceholderText("Escanéelo con el lector o escríbalo")
        columna.addWidget(self.campo_codigo)

        columna.addWidget(QLabel("Nombre del producto"))
        self.campo_nombre = QLineEdit(producto.nombre if producto else "")
        columna.addWidget(self.campo_nombre)

        # Venta por peso (D-037): el precio es el del kilo y en la caja se teclean los gramos.
        self.casilla_peso = QCheckBox("Se vende por peso (pan, pollo, jamón...)")
        self.casilla_peso.setChecked(bool(producto and producto.por_peso))
        self.casilla_peso.toggled.connect(self._rotular)
        columna.addWidget(self.casilla_peso)

        # Cigarros (fase 26, D-040): con débito o crédito, cada cajetilla lleva un recargo.
        self.casilla_cigarro = QCheckBox("Es cigarro  (recargo por cajetilla con débito o crédito)")
        self.casilla_cigarro.setChecked(bool(producto and producto.es_cigarro))
        columna.addWidget(self.casilla_cigarro)

        self.rotulo_precio = QLabel("Precio de venta")
        columna.addWidget(self.rotulo_precio)
        self.campo_precio = QLineEdit(str(producto.precio_clp) if producto else "")
        self.campo_precio.setPlaceholderText("1290")
        columna.addWidget(self.campo_precio)

        # Categoría (fase 32): se elige de la lista; "Nueva…" agrega una que falte.
        columna.addWidget(QLabel("Categoría"))
        self.campo_categoria = selector_de_categoria(
            categorias or [], producto.categoria_id if producto else None
        )
        columna.addLayout(fila_de_categoria(self.campo_categoria, self))

        # Proveedores (fase 33): pueden ser varios; se marcan en una lista aparte.
        columna.addWidget(QLabel("Proveedores"))
        fila_proveedores = QHBoxLayout()
        self.texto_proveedores = QLabel()
        self.texto_proveedores.setWordWrap(True)
        fila_proveedores.addWidget(self.texto_proveedores, stretch=1)
        self.boton_proveedores = QPushButton("Elegir…")
        self.boton_proveedores.setAutoDefault(False)
        self.boton_proveedores.clicked.connect(self._elegir_proveedores)
        fila_proveedores.addWidget(self.boton_proveedores)
        columna.addLayout(fila_proveedores)
        self._pintar_proveedores()

        self.rotulo_stock = QLabel("Stock")
        columna.addWidget(self.rotulo_stock)
        self.campo_stock = QLineEdit(str(producto.stock) if producto else "0")
        # El mínimo es cero, o el stock negativo que ya tenía (D-009): si no, el validador daría
        # por inválido lo que el propio formulario muestra.
        minimo = min(0, producto.stock) if producto else 0
        self.campo_stock.setValidator(QIntValidator(minimo, 9_999_999, self))
        columna.addWidget(self.campo_stock)

        # Stock mínimo propio (fase 32, lo pidió el cliente): con cuánto o menos sale en el informe
        # de reposición. Vacío: el general del catálogo, que es como empiezan todos.
        self.rotulo_minimo = QLabel("Stock mínimo")
        columna.addWidget(self.rotulo_minimo)
        self.campo_minimo = QLineEdit(
            "" if producto is None or producto.stock_minimo is None else str(producto.stock_minimo)
        )
        self.campo_minimo.setPlaceholderText(str(minimo_general))
        self.campo_minimo.setValidator(QIntValidator(0, 100_000, self))
        columna.addWidget(self.campo_minimo)
        self._rotular(self.casilla_peso.isChecked())

        self.error = QLabel()
        self.error.setObjectName("mensajeError")
        self.error.setWordWrap(True)
        self.error.hide()
        columna.addWidget(self.error)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botones.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        botones.button(QDialogButtonBox.StandardButton.Save).setObjectName("botonAccion")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self._validar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

        # Al crear, el foco va al código porque lo normal es escanearlo. Al editar va al
        # precio, porque cambiar precios es el 90% de las ediciones reales.
        (self.campo_precio if producto else self.campo_codigo).setFocus()

    def _pintar_proveedores(self) -> None:
        nombres = nombres_de(self._proveedores, self._proveedores_elegidos)
        self.texto_proveedores.setText(", ".join(nombres) if nombres else "Ninguno")

    def _elegir_proveedores(self) -> None:
        dialogo = DialogoElegirProveedores(
            self._proveedores, self._proveedores_elegidos, self._crear_proveedor, self
        )
        accepted = dialogo.exec()
        # Los que se crearon ahí existen aunque se cancele: la lista los tiene que conocer.
        self._proveedores = sorted(dialogo.proveedores, key=lambda v: v.nombre.casefold())
        if accepted:
            self._proveedores_elegidos = dialogo.elegidos
        self._pintar_proveedores()

    def _rotular(self, por_peso: bool) -> None:
        """Los rótulos dicen en qué unidad va cada número, que es lo fácil de confundir.

        Un producto por peso no puede ser cigarro: el recargo es por cajetilla.
        """
        if hasattr(self, "casilla_cigarro"):
            if por_peso:
                self.casilla_cigarro.setChecked(False)
            self.casilla_cigarro.setEnabled(not por_peso)
        if por_peso:
            self.rotulo_precio.setText("Precio de un kilo")
            self.rotulo_stock.setText("Stock en gramos  (no impide vender)")
        else:
            self.rotulo_precio.setText("Precio de venta")
            self.rotulo_stock.setText("Stock")
        # Lo que se vende por peso no entra en el informe de reposición: su mínimo no sirve.
        if hasattr(self, "campo_minimo"):
            self.rotulo_minimo.setVisible(not por_peso)
            self.campo_minimo.setVisible(not por_peso)

    def _validar(self) -> None:
        """Valida el formato antes de cerrar; las reglas de negocio las revisa el servicio."""
        if not self.campo_nombre.text().strip():
            return self._fallar("Escriba el nombre del producto.")
        try:
            precio = parsear_clp(self.campo_precio.text())
        except ValueError:
            return self._fallar("El precio debe ser un número, por ejemplo 1290.")
        if precio < 0:
            return self._fallar("El precio no puede ser negativo.")
        self.accept()

    def _fallar(self, mensaje: str) -> None:
        self.error.setText(mensaje)
        self.error.show()

    @property
    def datos(self) -> tuple[str, str, int, int | None, bool]:
        """Lo escrito. Al editar, el stock es None si no se tocó: así el servicio conserva el
        de la base, que pudo bajar con las ventas mientras el formulario estaba abierto."""
        texto_stock = self.campo_stock.text().strip()
        if self._producto is not None and texto_stock == str(self._producto.stock):
            stock = None
        else:
            stock = int(texto_stock or 0)
        return (
            self.campo_codigo.text().strip(),
            self.campo_nombre.text().strip(),
            parsear_clp(self.campo_precio.text()),
            stock,
            self.casilla_peso.isChecked(),
        )

    @property
    def es_cigarro(self) -> bool:
        return self.casilla_cigarro.isChecked()

    @property
    def categoria(self) -> str:
        """El nombre elegido o escrito; vacío si es "(Sin categoría)"."""
        return texto_de_categoria(self.campo_categoria)

    @property
    def proveedor_ids(self) -> list[int] | None:
        """Los proveedores marcados; None si no cambiaron desde que se abrió."""
        if set(self._proveedores_elegidos) == set(self._proveedores_al_abrir):
            return None
        return list(self._proveedores_elegidos)

    @property
    def stock_minimo(self) -> int | None:
        """El mínimo propio escrito; None si quedó vacío (usa el general)."""
        texto = self.campo_minimo.text().strip()
        return int(texto) if texto.isdigit() else None


def selector_de_categoria(categorias: list[Categoria], actual: int | None) -> QComboBox:
    """Las categorías existentes, para elegir de la lista (fase 32). No se escribe en él: así no
    nacen "Abarrote" y "abarrotes" por un error de tipeo. Una nueva se agrega con "Nueva…"."""
    selector = Desplegable()
    selector.addItem(SIN_CATEGORIA, None)
    for categoria in categorias:
        selector.addItem(categoria.nombre, categoria.id)
    indice = selector.findData(actual) if actual is not None else 0
    selector.setCurrentIndex(max(0, indice))
    return selector


def fila_de_categoria(selector: QComboBox, padre: QWidget) -> QHBoxLayout:
    """El selector con el botón "Nueva…" al lado."""
    fila = QHBoxLayout()
    fila.setSpacing(8)
    fila.addWidget(selector, 1)
    boton = QPushButton("Nueva…")
    boton.setToolTip("Agregar a la lista una categoría que no está")
    boton.clicked.connect(lambda: agregar_categoria(selector, padre))
    fila.addWidget(boton)
    return fila


def agregar_categoria(selector: QComboBox, padre: QWidget | None) -> None:
    """Pide el nombre de una categoría nueva y la deja elegida en el selector. Se crea de verdad
    al guardar; si ya estaba en la lista (sin mirar mayúsculas), se elige esa."""
    nombre = dialogos.pedir_texto(padre, "Nueva categoría", "Nombre de la categoría nueva")
    nombre = " ".join((nombre or "").split())
    if not nombre or nombre == SIN_CATEGORIA:
        return
    for indice in range(selector.count()):
        if selector.itemText(indice).casefold() == nombre.casefold():
            selector.setCurrentIndex(indice)
            return
    selector.addItem(nombre, None)
    selector.setCurrentIndex(selector.count() - 1)


def texto_de_categoria(selector: QComboBox) -> str:
    texto = " ".join(selector.currentText().split())
    return "" if texto in ("", SIN_CATEGORIA) else texto


class DialogoCategoria(QDialog):
    """Pone una categoría a varios productos de una vez, y administra las categorías (fase 32).

    El catálogo de la tienda tiene unos mil productos sin categoría: se seleccionan varios en la
    lista (Ctrl o Mayús) y se les pone la misma. Aquí también se cambia el nombre de una o se
    borra; borrarla deja a sus productos sin categoría, no los borra.
    """

    #: Qué pidió el usuario al cerrar.
    ASIGNAR, RENOMBRAR, BORRAR = "asignar", "renombrar", "borrar"

    def __init__(
        self, cantidad: int, categorias: list[Categoria], padre: QWidget | None = None
    ) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Categoría")
        self.setMinimumWidth(420)
        self.accion: str | None = None
        self._categorias = categorias

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(10)
        titulo = QLabel(
            "Categoría del producto seleccionado"
            if cantidad == 1
            else f"Categoría de los {cantidad} productos seleccionados"
        )
        titulo.setObjectName("tituloTarjeta")
        titulo.setWordWrap(True)
        columna.addWidget(titulo)
        ayuda = QLabel("Elija una de la lista.")
        ayuda.setObjectName("subtitulo")
        columna.addWidget(ayuda)
        self.campo = selector_de_categoria(categorias, None)
        self.campo.setCurrentIndex(1 if categorias else 0)
        self.campo.currentIndexChanged.connect(self._habilitar)
        columna.addLayout(fila_de_categoria(self.campo, self))

        administrar = QHBoxLayout()
        self.boton_renombrar = QPushButton("Cambiar nombre…")
        self.boton_renombrar.clicked.connect(lambda: self._cerrar_con(self.RENOMBRAR))
        administrar.addWidget(self.boton_renombrar)
        self.boton_borrar = QPushButton("Borrar categoría")
        self.boton_borrar.setObjectName("botonPeligro")
        self.boton_borrar.clicked.connect(lambda: self._cerrar_con(self.BORRAR))
        administrar.addWidget(self.boton_borrar)
        administrar.addStretch()
        columna.addLayout(administrar)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        aceptar = botones.button(QDialogButtonBox.StandardButton.Ok)
        aceptar.setText("Asignar")
        aceptar.setObjectName("botonAccion")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(lambda: self._cerrar_con(self.ASIGNAR))
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)
        self._habilitar()

    @property
    def categoria(self) -> str:
        return texto_de_categoria(self.campo)

    def existente(self) -> Categoria | None:
        """La categoría de la lista que está elegida, si lo escrito es una que ya existe."""
        texto = self.categoria.casefold()
        return next((c for c in self._categorias if c.nombre.casefold() == texto), None)

    def _habilitar(self, *_args) -> None:
        hay = self.existente() is not None
        self.boton_renombrar.setEnabled(hay)
        self.boton_borrar.setEnabled(hay)

    def _cerrar_con(self, accion: str) -> None:
        self.accion = accion
        self.accept()


class DialogoStock(QDialog):
    """Ajuste rápido del stock de un producto.

    Existe porque contar mercadería y corregir el sistema es lo que más se repite en una
    tienda, y hacerlo por el formulario completo obligaba a pasar por el código de barras, el
    nombre y el precio para tocar un número. Aquí solo está el número, con los saltos que se
    usan de verdad al recibir un pedido.

    No cambia nada más del producto: la vista le pasa al servicio el código, el nombre y el
    precio que ya tenía.
    """

    #: Saltos de los botones rápidos. Van de menor a mayor y en los dos sentidos.
    _SALTOS = (-10, -1, 1, 10)
    #: Los mismos para un producto por peso, en gramos: un kilo y cien gramos (D-037).
    _SALTOS_PESO = (-1000, -100, 100, 1000)

    def __init__(self, producto: Producto, padre: QWidget | None = None) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self._producto = producto
        self.setWindowTitle("Ajustar stock")
        self.setMinimumWidth(420)

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(6)

        titulo = QLabel("Ajustar stock")
        titulo.setObjectName("tituloPantalla")
        columna.addWidget(titulo)

        nombre = QLabel(producto.nombre)
        nombre.setObjectName("subtitulo")
        nombre.setWordWrap(True)
        columna.addWidget(nombre)
        columna.addSpacing(14)

        self._por_peso = producto.por_peso
        saltos = self._SALTOS_PESO if self._por_peso else self._SALTOS
        actual = QLabel(
            f"AHORA HAY {formatear_peso(producto.stock)}" if self._por_peso
            else f"AHORA HAY {producto.stock}"
        )
        actual.setObjectName("etiquetaTotal")
        columna.addWidget(actual)
        columna.addSpacing(6)

        fila = QHBoxLayout()
        fila.setSpacing(8)
        for salto in saltos[:2]:
            fila.addWidget(self._boton_salto(salto))

        self.campo = QLineEdit(str(producto.stock))
        # Como en el formulario: cero, o el negativo que ya tenía. Sin eso, Enter no hace nada
        # sobre un stock negativo, porque Qt no confirma un texto que su validador rechaza.
        self._minimo = min(0, producto.stock)
        self.campo.setValidator(QIntValidator(self._minimo, 9_999_999, self))
        self.campo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.campo.setMinimumWidth(110)
        self.campo.textChanged.connect(self._actualizar_resumen)
        self.campo.returnPressed.connect(self.accept)
        fila.addWidget(self.campo, stretch=1)

        for salto in saltos[2:]:
            fila.addWidget(self._boton_salto(salto))
        columna.addLayout(fila)
        columna.addSpacing(10)

        self.resumen = QLabel()
        self.resumen.setObjectName("subtitulo")
        self.resumen.setAlignment(Qt.AlignmentFlag.AlignCenter)
        columna.addWidget(self.resumen)
        columna.addSpacing(6)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botones.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        botones.button(QDialogButtonBox.StandardButton.Save).setObjectName("botonAccion")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

        self._actualizar_resumen()
        self.campo.setFocus()
        self.campo.selectAll()

    def _boton_salto(self, salto: int) -> QPushButton:
        boton = QPushButton(f"+{salto}" if salto > 0 else str(salto))
        boton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        boton.setFixedWidth(64)
        boton.clicked.connect(lambda _=False, s=salto: self._sumar(s))
        return boton

    def _sumar(self, salto: int) -> None:
        # El tope de abajo es cero, o el negativo que ya tenía (D-009): restar nunca lo deja
        # más negativo, y un −1 sobre −3 no puede saltar a cero, que sería sumar tres.
        self.campo.setText(str(max(self._minimo, self.stock + salto)))

    def _actualizar_resumen(self) -> None:
        diferencia = self.stock - self._producto.stock
        if diferencia == 0:
            self.resumen.setText("Sin cambios")
        elif self._por_peso:
            # El número del campo son gramos: el resumen lo dice en kilos para que se lea.
            verbo = "Entran" if diferencia > 0 else "Salen"
            self.resumen.setText(f"{verbo} {formatear_peso(abs(diferencia))}  ·  gramos en el campo")
        else:
            verbo = "Entran" if diferencia > 0 else "Salen"
            if abs(diferencia) == 1:
                verbo = verbo[:-1]  # "Entra 1 unidad", no "Entran 1 unidades"
            unidades = "unidad" if abs(diferencia) == 1 else "unidades"
            self.resumen.setText(f"{verbo} {abs(diferencia)} {unidades}")

    @property
    def stock(self) -> int:
        """Lo escrito, o el stock actual si el campo quedó vacío."""
        texto = self.campo.text().strip()
        return int(texto) if texto else self._producto.stock


class ProductosView(QWidget):
    """Listado y mantenimiento del catálogo."""

    salir_solicitado = Signal()
    #: Cuántos productos hay y cuántos se están mostrando. Lo pinta la cabecera de la
    #: ventana: en la fila de acciones no cabía junto al buscador y a cinco botones.
    resumen_cambiado = Signal(str)
    #: El administrador cambió el recargo de los cigarros: la venta tiene que releerlo.
    recargo_cambiado = Signal()

    def __init__(self, sesion: Sesion, padre: QWidget | None = None) -> None:
        super().__init__(padre)
        self._sesion = sesion
        self.usuario: Usuario | None = None
        self._productos: list[Producto] = []
        #: Las categorías (fase 32) y el mínimo de stock que pinta en rojo y lleva al informe.
        self._categorias: list[Categoria] = []
        self._stock_minimo = 5
        #: Los proveedores (fase 33) y los de cada producto, por id de producto.
        self._proveedores: list[Proveedor] = []
        self._proveedores_de: dict[int, list[int]] = {}
        #: Pide el PIN de un administrador para una acción (lo pone la ventana). Productos es
        #: de todos (D-038), pero el recargo cambia lo que pagan los clientes.
        self.autorizar_admin: Callable[[str], Usuario | None] = lambda _accion: None

        self._construir()

    def _construir(self) -> None:
        columna = QVBoxLayout(self)
        columna.setContentsMargins(28, 22, 28, 24)
        columna.setSpacing(16)

        fila = QHBoxLayout()
        fila.setSpacing(10)

        self.campo_filtro = QLineEdit()
        self.campo_filtro.setObjectName("campoBusqueda")
        self.campo_filtro.setPlaceholderText("Filtrar por nombre o código")
        # Sin mínimo, los cinco botones de la fila le dejaban un hueco donde no cabía ni el
        # texto de ayuda.
        self.campo_filtro.setMinimumWidth(280)
        self.campo_filtro.setClearButtonEnabled(True)
        self.campo_filtro.textChanged.connect(self._pintar)
        fila.addWidget(self.campo_filtro, stretch=1)

        # Filtro por categoría (fase 32).
        self.filtro_categoria = Desplegable()
        self.filtro_categoria.setMinimumWidth(220)
        self.filtro_categoria.currentIndexChanged.connect(self._pintar)
        fila.addWidget(self.filtro_categoria)
        columna.addLayout(fila)

        # Las acciones, en su propia fila desde la fase 32: con los dos filtros y seis botones,
        # una sola fila no cabía con la letra agrandada de la tienda (el filtro quedaba debajo
        # del selector y "Nuevo producto" cortado).
        fila = QHBoxLayout()
        fila.setSpacing(10)
        for texto, destino in (
            ("Nuevo producto", self.crear),
            ("Editar", self.editar),
            ("Stock", self.ajustar_stock),
            ("Categoría", self.cambiar_categoria),
            ("Proveedores", self.administrar_proveedores),
        ):
            boton = QPushButton(texto)
            # Dar de alta es la acción de la pantalla: va rellena y las demás de
            # contorno, que es lo que le da ritmo a una fila de botones iguales.
            if texto == "Nuevo producto":
                boton.setObjectName("botonAccion")
            boton.clicked.connect(destino)
            fila.addWidget(boton)

        fila.addStretch()
        self.boton_eliminar = QPushButton("Dar de baja")
        self.boton_eliminar.setObjectName("botonPeligro")
        self.boton_eliminar.clicked.connect(self.dar_de_baja)
        fila.addWidget(self.boton_eliminar)

        columna.addLayout(fila)

        self.tabla = QTableWidget(0, len(_COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(_COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # Varios a la vez (Ctrl o Mayús), para ponerles categoría de una vez (fase 32). Editar,
        # Stock y Dar de baja actúan sobre la fila actual, como antes.
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.doubleClicked.connect(self.editar)

        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        cabecera.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(COL_CATEGORIA, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(COL_PROVEEDORES, QHeaderView.ResizeMode.ResizeToContents)
        tablas.alinear_cabeceras(
            self.tabla,
            (
                tablas.IZQUIERDA,
                tablas.IZQUIERDA,
                tablas.DERECHA,
                tablas.CENTRO,
                tablas.IZQUIERDA,
                tablas.IZQUIERDA,
            ),
        )
        columna.addWidget(self.tabla, stretch=1)
        columna.addLayout(self._fila_recargo())

    def _fila_recargo(self) -> QHBoxLayout:
        """El recargo de los cigarros con tarjeta (fase 26), a la vista de todos y debajo de la
        lista, que es donde se marcan los cigarros. Cambiarlo pide el PIN del dueño."""
        fila = QHBoxLayout()
        fila.setSpacing(10)
        # El informe de reposición (fase 32), abajo, junto a lo demás que no es de un producto.
        self.boton_reponer = QPushButton("Reponer (PDF)")
        self.boton_reponer.setToolTip("Los productos con poco stock, para hacer el pedido")
        self.boton_reponer.clicked.connect(self.informe_reposicion)
        fila.addWidget(self.boton_reponer)
        self.etiqueta_recargo = QLabel()
        self.etiqueta_recargo.setObjectName("subtitulo")
        self.etiqueta_recargo.setWordWrap(True)
        fila.addWidget(self.etiqueta_recargo, stretch=1)
        self.boton_recargo = QPushButton("Cambiar recargo")
        self.boton_recargo.setToolTip("Pide el PIN de un administrador")
        self.boton_recargo.clicked.connect(self.cambiar_recargo)
        fila.addWidget(self.boton_recargo)
        return fila

    # ------------------------------------------------------------------ datos

    def recargar(self) -> None:
        self._productos = self._sesion.listar_productos()
        try:
            self._categorias = self._sesion.listar_categorias()
            self._stock_minimo = self._sesion.stock_minimo()
            self._proveedores = self._sesion.listar_proveedores()
            vinculos: dict[int, list[int]] = {}
            for producto_id, proveedor_id in self._sesion.vinculos_de_proveedores():
                vinculos.setdefault(producto_id, []).append(proveedor_id)
            self._proveedores_de = vinculos
        except ErrorDominio:
            pass  # se quedan las de antes: la lista de productos sigue sirviendo
        self._pintar_filtro_categoria()
        self._pintar()
        self._pintar_recargo()
        self.campo_filtro.setFocus()

    def _pintar_recargo(self) -> None:
        try:
            monto = self._sesion.recargo_cigarro()
        except ErrorDominio:
            self.etiqueta_recargo.setText("No se pudo leer el recargo de los cigarros.")
            return
        if monto:
            texto = (
                f"Cigarros con débito o crédito: {formatear_clp(monto)} más por cajetilla. "
                "Escriba «cigarro» en el filtro para ver los marcados."
            )
        else:
            texto = "Cigarros con débito o crédito: sin recargo."
        self.etiqueta_recargo.setText(texto)

    def cambiar_recargo(self) -> None:
        """Cambia el recargo por cajetilla, para las dos cajas. Solo un administrador."""
        from .efectivo_view import DialogoMonto

        if self.usuario is not None and self.usuario.es_admin:
            admin = self.usuario
        else:
            admin = self.autorizar_admin("cambiar el recargo de los cigarros")
        if admin is None:
            return
        try:
            actual = self._sesion.recargo_cigarro()
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        respuesta = DialogoMonto.pedir(
            "Recargo de los cigarros",
            "¿Cuánto se suma por cada cajetilla pagada con débito o crédito?",
            self,
            ayuda="Vale para las dos cajas desde la próxima venta. Con 0 no se cobra recargo.",
            valor_inicial=actual,
            texto_aceptar="Guardar",
        )
        if respuesta is None:
            return
        try:
            self._sesion.fijar_recargo_cigarro(admin, respuesta[0])
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self._pintar_recargo()
        self.recargo_cambiado.emit()

    def repintar(self) -> None:
        """Vuelve a pintar la tabla tras un cambio de tema.

        El rojo del stock bajo se fija celda a celda, así que la hoja de estilos no lo
        alcanza y quedaría con el tono del tema anterior.
        """
        self._pintar()

    def _nombres_de_categoria(self) -> dict[int, str]:
        return {c.id: c.nombre for c in self._categorias if c.id is not None}

    def _texto_proveedores(self, producto: Producto) -> str:
        return ", ".join(nombres_de(self._proveedores, self._proveedores_de.get(producto.id, [])))

    def _pintar_filtro_categoria(self) -> None:
        """Rehace el filtro conservando lo elegido, si sigue existiendo."""
        elegido = self.filtro_categoria.currentData()
        self.filtro_categoria.blockSignals(True)
        self.filtro_categoria.clear()
        self.filtro_categoria.addItem(TODAS_LAS_CATEGORIAS, "todas")
        self.filtro_categoria.addItem(SIN_CATEGORIA, "ninguna")
        for categoria in self._categorias:
            self.filtro_categoria.addItem(
                f"{categoria.nombre}  ({categoria.productos})", categoria.id
            )
        indice = self.filtro_categoria.findData(elegido) if elegido is not None else 0
        self.filtro_categoria.setCurrentIndex(max(0, indice))
        self.filtro_categoria.blockSignals(False)

    def _visibles(self) -> list[Producto]:
        texto = self.campo_filtro.text().strip().lower()
        elegida = self.filtro_categoria.currentData()
        nombres = self._nombres_de_categoria()
        productos = self._productos
        if elegida == "ninguna":
            productos = [p for p in productos if p.categoria_id is None]
        elif elegida not in (None, "todas"):
            productos = [p for p in productos if p.categoria_id == elegida]
        if not texto:
            return productos
        return [
            p
            for p in productos
            if texto in p.nombre.lower()
            or texto in p.codigo_barras.lower()
            or (p.es_cigarro and texto in "cigarro")
            or texto in nombres.get(p.categoria_id, "").lower()
            or texto in self._texto_proveedores(p).lower()
        ]

    def _pintar(self) -> None:
        from PySide6.QtGui import QBrush, QColor

        from . import estilos

        visibles = self._visibles()
        nombres = self._nombres_de_categoria()
        rojo = QBrush(QColor(estilos.actual.error))
        # Vaciando antes de llenar (fase 23): refiltrar o volver a la pantalla con el catálogo
        # de la tienda congelaba la caja minutos. Ver `tablas.rellenar`.
        with tablas.rellenar(self.tabla, len(visibles)):
            for fila, producto in enumerate(visibles):
                self.tabla.setItem(fila, 0, QTableWidgetItem(producto.codigo_barras))
                self.tabla.setItem(
                    fila,
                    1,
                    QTableWidgetItem(
                        f"{producto.nombre}   · cigarro" if producto.es_cigarro else producto.nombre
                    ),
                )

                texto_precio = formatear_clp(producto.precio_clp)
                precio = QTableWidgetItem(
                    f"{texto_precio}/kg" if producto.por_peso else texto_precio
                )
                precio.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tabla.setItem(fila, 2, precio)

                stock = QTableWidgetItem(
                    formatear_peso(producto.stock) if producto.por_peso else str(producto.stock)
                )
                stock.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                # El stock de un producto por peso no impide vender: no se marca como bajo. El
                # rojo sigue al mismo mínimo que el informe de reposición (fase 32).
                minimo = (
                    producto.stock_minimo
                    if producto.stock_minimo is not None
                    else self._stock_minimo
                )
                if not producto.por_peso and producto.stock <= minimo:
                    stock.setForeground(rojo)
                self.tabla.setItem(fila, 3, stock)
                self.tabla.setItem(
                    fila, COL_CATEGORIA, QTableWidgetItem(nombres.get(producto.categoria_id, ""))
                )
                # Acortado: con tres o cuatro proveedores la columna le quitaría el ancho al
                # nombre del producto. Completo, en el texto de ayuda y en el formulario.
                texto = self._texto_proveedores(producto)
                celda = QTableWidgetItem(
                    texto if len(texto) <= _LARGO_PROVEEDORES else texto[: _LARGO_PROVEEDORES - 1] + "…"
                )
                if celda.text() != texto:
                    celda.setToolTip(texto)
                self.tabla.setItem(fila, COL_PROVEEDORES, celda)

        total = len(self._productos)
        mostrados = len(visibles)
        self.resumen_cambiado.emit(
            f"{total} productos en el catálogo"
            if total == mostrados
            else f"{mostrados} de {total} productos, filtrados"
        )

    def _seleccionado(self) -> Producto | None:
        fila = self.tabla.currentRow()
        visibles = self._visibles()
        if fila < 0 or fila >= len(visibles):
            return None
        return visibles[fila]

    def _seleccionados(self) -> list[Producto]:
        """Todas las filas marcadas (fase 32); si no hay ninguna marcada, la actual."""
        visibles = self._visibles()
        filas = sorted({indice.row() for indice in self.tabla.selectionModel().selectedRows()})
        elegidos = [visibles[f] for f in filas if 0 <= f < len(visibles)]
        if not elegidos and (actual := self._seleccionado()) is not None:
            elegidos = [actual]
        return elegidos

    # ------------------------------------------------------------------ acciones

    def crear(self) -> None:
        dialogo = DialogoProducto(
            self,
            categorias=self._categorias,
            minimo_general=self._stock_minimo,
            proveedores=self._proveedores,
            crear_proveedor=self._crear_proveedor,
        )
        if not dialogo.exec():
            return
        codigo, nombre, precio, stock, por_peso = dialogo.datos
        reactivar = False
        while True:
            try:
                creado = self._sesion.crear_producto(
                    self.usuario,
                    codigo,
                    nombre,
                    precio,
                    stock,
                    por_peso,
                    es_cigarro=dialogo.es_cigarro,
                    reactivar=reactivar,
                )
                break
            except ProductoDeBaja as error:
                # Fase 29: el código es de un producto dado de baja. Antes decía "ya existe" y
                # no aparecía en ninguna lista; ahora dice cuál es y ofrece traerlo de vuelta.
                if reactivar or not dialogos.confirmar(
                    self,
                    "Producto dado de baja",
                    f"{error}\n\n¿Volver a activarlo con los datos que escribió?\n"
                    "Sus ventas anteriores se conservan.",
                    texto_si="Sí, activarlo",
                ):
                    return
                reactivar = True
            except ErrorDominio as error:
                dialogos.mostrar_error(self, str(error))
                return
        if self._poner_categoria([creado], getattr(dialogo, "categoria", None)):
            self._poner_minimo(creado, dialogo)
            self._poner_proveedores(creado, dialogo)
        self.recargar()

    def _categoria_por_nombre(self, nombre: str) -> int | None:
        """El id de esa categoría; si no existe, la crea. Vacío: sin categoría."""
        if not nombre:
            return None
        existente = next(
            (c for c in self._categorias if c.nombre.casefold() == nombre.casefold()), None
        )
        if existente is not None:
            return existente.id
        return self._sesion.crear_categoria(self.usuario, nombre).id

    def _poner_categoria(self, productos: list[Producto], nombre: str | None) -> bool:
        """Pone esa categoría a esos productos, si cambió. None: no tocarla."""
        if nombre is None or not productos:
            return True
        try:
            categoria_id = self._categoria_por_nombre(nombre)
            cambian = [p.id for p in productos if p.categoria_id != categoria_id]
            if cambian:
                self._sesion.asignar_categoria(self.usuario, cambian, categoria_id)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return False
        return True

    def _poner_minimo(self, producto: Producto, dialogo) -> None:
        """Guarda el mínimo propio del formulario, si cambió (fase 32)."""
        if not hasattr(dialogo, "stock_minimo"):
            return
        minimo = dialogo.stock_minimo
        if minimo == producto.stock_minimo:
            return
        try:
            self._sesion.fijar_stock_minimo_de(self.usuario, [producto.id], minimo)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))

    def _crear_proveedor(self, nombre: str) -> Proveedor | None:
        """Da de alta un proveedor desde el formulario de un producto (fase 33)."""
        try:
            nuevo = self._sesion.crear_proveedor(self.usuario, nombre)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return None
        self._proveedores.append(nuevo)
        return nuevo

    def _poner_proveedores(self, producto: Producto, dialogo) -> None:
        """Guarda los proveedores marcados en el formulario, si cambiaron (fase 33)."""
        ids = getattr(dialogo, "proveedor_ids", None)
        if ids is None or producto.id is None:
            return
        try:
            self._sesion.fijar_proveedores_de(self.usuario, producto.id, ids)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))

    def administrar_proveedores(self) -> None:
        """La lista de proveedores, y ponérselos o quitárselos a los productos marcados."""
        marcados = self.tabla.selectionModel().selectedRows()
        elegidos = self._seleccionados() if marcados else []
        dialogo = DialogoProveedores(self._sesion, self.usuario, elegidos, self)
        dialogo.exec()
        if not dialogo.hubo_cambios:
            return
        codigos = {p.codigo_barras for p in elegidos}
        self.recargar()
        for fila, producto in enumerate(self._visibles()):
            if producto.codigo_barras in codigos:
                self.tabla.selectRow(fila)

    def _al_dia(self, producto: Producto) -> Producto | None:
        """El producto como está ahora en la base, no como se cargó la lista.

        La lista se carga al entrar en la pantalla, y las cajas siguen vendiendo mientras
        tanto: un formulario abierto con esos datos mostraría un stock que ya no es (fase 22).
        """
        try:
            return self._sesion.consultar_por_codigo(
                producto.codigo_barras, registrar_faltante=False
            )
        except ProductoNoEncontrado:
            dialogos.mostrar_error(
                self, f"{producto.nombre} ya no está en el catálogo. Se actualizó la lista."
            )
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
        self.recargar()
        return None

    def editar(self) -> None:
        producto = self._seleccionado()
        if producto is None:
            dialogos.mostrar_error(self, "Seleccione primero un producto de la lista.")
            return
        producto = self._al_dia(producto)
        if producto is None:
            return

        dialogo = DialogoProducto(
            self,
            producto,
            categorias=self._categorias,
            minimo_general=self._stock_minimo,
            proveedores=self._proveedores,
            proveedor_ids=self._proveedores_de.get(producto.id, []),
            crear_proveedor=self._crear_proveedor,
        )
        if not dialogo.exec():
            return
        codigo, nombre, precio, stock, por_peso = dialogo.datos
        try:
            self._sesion.actualizar_producto(
                self.usuario,
                producto.id,
                codigo,
                nombre,
                precio,
                stock,
                por_peso,
                es_cigarro=dialogo.es_cigarro,
            )
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        if self._poner_categoria([producto], getattr(dialogo, "categoria", None)):
            self._poner_minimo(producto, dialogo)
            self._poner_proveedores(producto, dialogo)
        self.recargar()

    def ajustar_stock(self) -> None:
        """Cambia solo la cantidad del producto seleccionado."""
        producto = self._seleccionado()
        if producto is None:
            dialogos.mostrar_error(self, "Seleccione primero un producto de la lista.")
            return
        producto = self._al_dia(producto)
        if producto is None:
            return

        dialogo = DialogoStock(producto, self)
        if not dialogo.exec() or dialogo.stock == producto.stock:
            return

        try:
            self._sesion.actualizar_producto(
                self.usuario,
                producto.id,
                producto.codigo_barras,
                producto.nombre,
                producto.precio_clp,
                dialogo.stock,
            )
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return

        self.recargar()
        # Recargar deshace la selección, y lo normal al contar mercadería es ajustar varios
        # productos seguidos: devolver la fila donde estaba ahorra buscarla otra vez.
        self.seleccionar_codigo(producto.codigo_barras)

    def seleccionar_codigo(self, codigo: str) -> None:
        """Deja seleccionada la fila de ese código, si sigue a la vista."""
        for fila, producto in enumerate(self._visibles()):
            if producto.codigo_barras == codigo:
                self.tabla.selectRow(fila)
                self.tabla.scrollToItem(self.tabla.item(fila, 0))
                return

    def dar_de_baja(self) -> None:
        producto = self._seleccionado()
        if producto is None:
            dialogos.mostrar_error(self, "Seleccione primero un producto de la lista.")
            return

        if not dialogos.confirmar(
            self,
            "Dar de baja",
            f"{producto.nombre}\n\nDejará de aparecer en las búsquedas y no se podrá "
            "vender.\nLas ventas anteriores no se modifican.\n\n¿Desea darlo de baja?",
            texto_si="Sí, dar de baja",
        ):
            return

        try:
            self._sesion.desactivar_producto(self.usuario, producto.id)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self.recargar()

    def cambiar_categoria(self) -> None:
        """Categoría de los productos marcados; también renombrar o borrar una (fase 32)."""
        elegidos = self._seleccionados()
        if not elegidos:
            dialogos.mostrar_error(
                self,
                "Seleccione primero uno o varios productos de la lista "
                "(con Ctrl o Mayús se marcan varios).",
            )
            return
        dialogo = DialogoCategoria(len(elegidos), self._categorias, self)
        if not dialogo.exec():
            return
        codigos = {p.codigo_barras for p in elegidos}
        if dialogo.accion == DialogoCategoria.ASIGNAR:
            if not self._poner_categoria(elegidos, dialogo.categoria):
                return
        elif dialogo.accion == DialogoCategoria.RENOMBRAR:
            categoria = dialogo.existente()
            if categoria is None:
                return
            nuevo = dialogos.pedir_texto(
                self, "Cambiar nombre", f"Nuevo nombre para «{categoria.nombre}»", categoria.nombre
            )
            if nuevo is None:
                return
            try:
                self._sesion.renombrar_categoria(self.usuario, categoria.id, nuevo)
            except ErrorDominio as error:
                dialogos.mostrar_error(self, str(error))
                return
        elif dialogo.accion == DialogoCategoria.BORRAR:
            categoria = dialogo.existente()
            if categoria is None or not dialogos.confirmar(
                self,
                "Borrar categoría",
                f"«{categoria.nombre}» tiene {categoria.productos} producto(s).\n\n"
                "Quedarán sin categoría; no se borra ningún producto.\n\n¿Borrarla?",
                texto_si="Sí, borrarla",
            ):
                return
            try:
                self._sesion.eliminar_categoria(self.usuario, categoria.id)
            except ErrorDominio as error:
                dialogos.mostrar_error(self, str(error))
                return
        self.recargar()
        for fila, producto in enumerate(self._visibles()):
            if producto.codigo_barras in codigos:
                self.tabla.selectRow(fila)

    def informe_reposicion(self) -> None:
        """El PDF con lo que tiene el mínimo de stock o menos, para hacer el pedido (fase 32)."""
        from . import informe_reposicion

        minimo = dialogos.pedir_entero(
            self,
            "Informe de reposición",
            "Stock mínimo general",
            self._stock_minimo,
            0,
            100_000,
            ayuda=(
                "Se usa en los productos que no tienen su propio mínimo. En el informe salen "
                "los que tienen su mínimo o menos en stock."
            ),
            texto_aceptar="Generar PDF",
        )
        if minimo is None:
            return
        try:
            if minimo != self._stock_minimo:
                self._sesion.fijar_stock_minimo(self.usuario, minimo)
                self._stock_minimo = minimo
            productos = self._sesion.productos_para_reponer()
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self._pintar()
        if not productos:
            dialogos.mostrar_info(
                self,
                "Ningún producto está en su mínimo de stock o por debajo. No hay nada que reponer.",
                "Informe de reposición",
            )
            return
        try:
            vinculos: dict[int, list[int]] = {}
            for producto_id, proveedor_id in self._sesion.vinculos_de_proveedores():
                vinculos.setdefault(producto_id, []).append(proveedor_id)
            self._proveedores = self._sesion.listar_proveedores()
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        proveedores = {
            p.id: nombres_de(self._proveedores, vinculos.get(p.id, [])) for p in productos
        }
        try:
            ruta = informe_reposicion.generar_pdf(
                productos,
                self._nombres_de_categoria(),
                minimo,
                proveedores=proveedores,
                fichas=self._proveedores,
                preparado_por=self.usuario.nombre if self.usuario else None,
            )
        except OSError as error:
            dialogos.mostrar_error(self, f"No se pudo guardar el informe.\n\n{error}")
            return
        if not informe_reposicion.abrir(ruta):
            dialogos.mostrar_info(self, f"El informe quedó guardado en:\n{ruta}", "Informe de reposición")
