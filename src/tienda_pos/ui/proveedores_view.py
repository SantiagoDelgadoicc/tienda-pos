"""Pantalla Proveedores (fase 34): la ficha de contacto de cada uno y los productos que trae.

Lo pidió el cliente el 2026-12-14: "un apartado de proveedores donde llenar la info de contacto,
que eso se refleje en el informe, y de ahí asignar qué productos provee cada proveedor". La lista
de proveedores ya existía como ventana dentro de Productos (fase 33); ahora tiene su pantalla en
la barra lateral. A la izquierda la lista; a la derecha la ficha del elegido, con sus datos y sus
productos, y el botón para marcar cuáles trae.

Para cualquier empleado con sesión, como Productos (D-038): el servicio lo vuelve a comprobar.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..domain.errors import ErrorDominio
from ..domain.models import Producto, Proveedor, Usuario
from ..red.sesion import Sesion
from . import dialogos, estilos, tablas
from .proveedores_dialogo import DialogoDatosProveedor, DialogoProductosDeProveedor

_COLUMNAS = ("Proveedor", "Contacto", "Teléfono", "Productos")
_ANCHO_FICHA = 400


class ProveedoresView(QWidget):
    """Lista de proveedores, ficha de contacto y productos de cada uno."""

    salir_solicitado = Signal()
    #: Cuántos proveedores hay. Lo pinta la cabecera, como en Productos.
    resumen_cambiado = Signal(str)

    def __init__(self, sesion: Sesion, padre: QWidget | None = None) -> None:
        super().__init__(padre)
        self._sesion = sesion
        #: Quien opera. Lo fija la ventana al entrar.
        self.usuario: Usuario | None = None
        self._proveedores: list[Proveedor] = []
        self._visibles: list[Proveedor] = []
        self._productos: list[Producto] = []
        #: Los productos (activos) de cada proveedor, por id de proveedor.
        self._productos_de: dict[int, list[int]] = {}
        self._construir()

    # ------------------------------------------------------------------ construcción

    def _construir(self) -> None:
        fila_principal = QHBoxLayout(self)
        fila_principal.setContentsMargins(28, 22, 28, 24)
        fila_principal.setSpacing(20)

        izquierda = QVBoxLayout()
        izquierda.setSpacing(16)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.campo_filtro = QLineEdit()
        self.campo_filtro.setObjectName("campoBusqueda")
        self.campo_filtro.setPlaceholderText("Buscar proveedor o contacto")
        self.campo_filtro.setClearButtonEnabled(True)
        self.campo_filtro.textChanged.connect(lambda _t: self._pintar())
        fila.addWidget(self.campo_filtro, stretch=1)
        self.boton_nuevo = QPushButton("Nuevo proveedor")
        self.boton_nuevo.setObjectName("botonAccion")
        self.boton_nuevo.clicked.connect(self.crear)
        fila.addWidget(self.boton_nuevo)
        izquierda.addLayout(fila)

        self.tabla = QTableWidget(0, len(_COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(_COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.itemSelectionChanged.connect(self._pintar_ficha)
        self.tabla.doubleClicked.connect(self.editar)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cabecera.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        tablas.alinear_cabeceras(
            self.tabla, (tablas.IZQUIERDA, tablas.IZQUIERDA, tablas.IZQUIERDA, tablas.CENTRO)
        )
        izquierda.addWidget(self.tabla, stretch=1)

        self.vacio = QLabel(
            "Todavía no hay proveedores. Pulse «Nuevo proveedor» para agregar el primero."
        )
        self.vacio.setObjectName("subtitulo")
        self.vacio.setWordWrap(True)
        self.vacio.hide()
        izquierda.addWidget(self.vacio)
        fila_principal.addLayout(izquierda, stretch=1)

        fila_principal.addWidget(self._ficha())

    def _ficha(self) -> QFrame:
        """La tarjeta de la derecha: datos del proveedor elegido y sus productos."""
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        tarjeta.setFixedWidth(_ANCHO_FICHA)
        estilos.aplicar_sombra(tarjeta)
        columna = QVBoxLayout(tarjeta)
        columna.setContentsMargins(22, 20, 22, 20)
        columna.setSpacing(10)

        self.titulo_ficha = QLabel()
        self.titulo_ficha.setObjectName("tituloTarjeta")
        self.titulo_ficha.setWordWrap(True)
        columna.addWidget(self.titulo_ficha)

        rejilla = QGridLayout()
        rejilla.setHorizontalSpacing(12)
        rejilla.setVerticalSpacing(6)
        self._datos: dict[str, QLabel] = {}
        for fila, (clave, rotulo) in enumerate(
            (("contacto", "Contacto"), ("telefono", "Teléfono"), ("correo", "Correo"))
        ):
            nombre = QLabel(rotulo)
            nombre.setObjectName("subtitulo")
            rejilla.addWidget(nombre, fila, 0, Qt.AlignmentFlag.AlignTop)
            valor = QLabel()
            valor.setWordWrap(True)
            # Se puede seleccionar y copiar: el teléfono o el correo se pegan en el celular.
            valor.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            rejilla.addWidget(valor, fila, 1)
            self._datos[clave] = valor
        rejilla.setColumnStretch(1, 1)
        columna.addLayout(rejilla)

        self.descripcion = QLabel()
        self.descripcion.setObjectName("subtitulo")
        self.descripcion.setWordWrap(True)
        columna.addWidget(self.descripcion)

        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.boton_editar = QPushButton("Editar datos")
        self.boton_editar.clicked.connect(self.editar)
        fila.addWidget(self.boton_editar)
        fila.addStretch()
        self.boton_borrar = QPushButton("Borrar")
        self.boton_borrar.setObjectName("botonPeligro")
        self.boton_borrar.clicked.connect(self.borrar)
        fila.addWidget(self.boton_borrar)
        columna.addLayout(fila)

        separador = QFrame()
        separador.setFrameShape(QFrame.Shape.HLine)
        separador.setObjectName("separador")
        columna.addWidget(separador)

        self.titulo_productos = QLabel()
        self.titulo_productos.setObjectName("tituloTarjeta")
        columna.addWidget(self.titulo_productos)
        self.lista_productos = QListWidget()
        self.lista_productos.setObjectName("listaProveedores")
        self.lista_productos.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.lista_productos.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        columna.addWidget(self.lista_productos, stretch=1)
        self.sin_productos = QLabel("Todavía no tiene productos. Márquelos con el botón de abajo.")
        self.sin_productos.setObjectName("subtitulo")
        self.sin_productos.setWordWrap(True)
        self.sin_productos.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        # Con estiramiento: cuando no hay lista, este texto ocupa su lugar y la ficha no se
        # reparte el alto entre las demás filas.
        columna.addWidget(self.sin_productos, stretch=1)
        self.boton_productos = QPushButton("Elegir productos…")
        self.boton_productos.setObjectName("botonAccion")
        self.boton_productos.clicked.connect(self.elegir_productos)
        columna.addWidget(self.boton_productos)

        self.ninguno = QLabel("Elija un proveedor de la lista para ver sus datos y sus productos.")
        self.ninguno.setObjectName("subtitulo")
        self.ninguno.setWordWrap(True)
        self.ninguno.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        columna.addWidget(self.ninguno, stretch=1)
        self._contenido_ficha = (
            self.titulo_ficha,
            self.descripcion,
            self.boton_editar,
            self.boton_borrar,
            separador,
            self.titulo_productos,
            self.lista_productos,
            self.sin_productos,
            self.boton_productos,
            *self._datos.values(),
            *(rejilla.itemAt(i).widget() for i in range(rejilla.count())),
        )
        return tarjeta

    # ------------------------------------------------------------------ datos

    def recargar(self, elegir: int | None = None) -> None:
        """Vuelve a leer proveedores, vínculos y productos. Se llama al entrar a la pantalla."""
        elegido = elegir if elegir is not None else self._id_elegido()
        try:
            self._proveedores = self._sesion.listar_proveedores()
            self._productos = self._sesion.listar_productos()
            productos_de: dict[int, list[int]] = {}
            for producto_id, proveedor_id in self._sesion.vinculos_de_proveedores():
                productos_de.setdefault(proveedor_id, []).append(producto_id)
            self._productos_de = productos_de
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
        self._pintar(elegido)
        self.campo_filtro.setFocus()

    def repintar(self) -> None:
        """Tras un cambio de tema: la sombra de la tarjeta toma el color nuevo."""
        self._pintar(self._id_elegido())

    def _pintar(self, elegir: int | None = None) -> None:
        elegido = elegir if elegir is not None else self._id_elegido()
        buscado = self.campo_filtro.text().casefold().split()
        self._visibles = [
            p
            for p in self._proveedores
            if all(palabra in f"{p.nombre} {p.contacto}".casefold() for palabra in buscado)
        ]
        with tablas.rellenar(self.tabla, len(self._visibles)):
            for fila, proveedor in enumerate(self._visibles):
                self.tabla.setItem(fila, 0, QTableWidgetItem(proveedor.nombre))
                self.tabla.setItem(fila, 1, QTableWidgetItem(proveedor.contacto))
                self.tabla.setItem(fila, 2, QTableWidgetItem(proveedor.telefono))
                cuantos = QTableWidgetItem(str(proveedor.productos))
                cuantos.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabla.setItem(fila, 3, cuantos)
        for fila, proveedor in enumerate(self._visibles):
            if proveedor.id == elegido:
                self.tabla.selectRow(fila)
                break
        else:
            if self._visibles:
                self.tabla.selectRow(0)
        self.vacio.setVisible(not self._proveedores)
        total = len(self._proveedores)
        self.resumen_cambiado.emit("1 proveedor" if total == 1 else f"{total} proveedores")
        self._pintar_ficha()

    def _id_elegido(self) -> int | None:
        proveedor = self.elegido()
        return proveedor.id if proveedor else None

    def elegido(self) -> Proveedor | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        fila = filas[0].row()
        return self._visibles[fila] if 0 <= fila < len(self._visibles) else None

    def _pintar_ficha(self) -> None:
        proveedor = self.elegido()
        for widget in self._contenido_ficha:
            widget.setVisible(proveedor is not None)
        self.ninguno.setVisible(proveedor is None)
        if proveedor is None:
            return
        self.titulo_ficha.setText(proveedor.nombre)
        apagado = estilos.actual.texto_apagado
        for clave, valor in (
            ("contacto", proveedor.contacto),
            ("telefono", proveedor.telefono),
            ("correo", proveedor.correo),
        ):
            etiqueta = self._datos[clave]
            etiqueta.setText(valor or "Sin anotar")
            etiqueta.setStyleSheet("" if valor else f"color: {apagado};")
        self.descripcion.setText(proveedor.descripcion)
        self.descripcion.setVisible(bool(proveedor.descripcion))

        ids = set(self._productos_de.get(proveedor.id, []))
        suyos = sorted(
            (p for p in self._productos if p.id in ids and p.activo),
            key=lambda p: p.nombre.casefold(),
        )
        self.titulo_productos.setText(
            "Productos que trae"
            if not suyos
            else "Trae 1 producto" if len(suyos) == 1 else f"Trae {len(suyos)} productos"
        )
        self.lista_productos.clear()
        for producto in suyos:
            self.lista_productos.addItem(QListWidgetItem(producto.nombre))
        self.lista_productos.setVisible(bool(suyos))
        self.sin_productos.setVisible(not suyos)

    # ------------------------------------------------------------------ acciones

    def crear(self) -> None:
        dialogo = DialogoDatosProveedor(self)
        if not dialogo.exec():
            return
        try:
            nuevo = self._sesion.crear_proveedor(self.usuario, *dialogo.ficha)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self.campo_filtro.clear()
        self.recargar(elegir=nuevo.id)

    def editar(self) -> None:
        proveedor = self.elegido()
        if proveedor is None:
            return
        dialogo = DialogoDatosProveedor(self, proveedor)
        if not dialogo.exec():
            return
        try:
            self._sesion.editar_proveedor(self.usuario, proveedor.id, *dialogo.ficha)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            self.recargar()
            return
        self.recargar(elegir=proveedor.id)

    def borrar(self) -> None:
        proveedor = self.elegido()
        if proveedor is None:
            return
        trae = "1 producto" if proveedor.productos == 1 else f"{proveedor.productos} productos"
        if not dialogos.confirmar(
            self,
            "Borrar proveedor",
            f"«{proveedor.nombre}» trae {trae}.\n\n"
            "Esos productos se quedan, sin este proveedor; no se borra ninguno.\n\n¿Borrarlo?",
            texto_si="Sí, borrarlo",
        ):
            return
        try:
            self._sesion.eliminar_proveedor(self.usuario, proveedor.id)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
        self.recargar()

    def elegir_productos(self) -> None:
        proveedor = self.elegido()
        if proveedor is None:
            return
        dialogo = DialogoProductosDeProveedor(
            proveedor, self._productos, self._productos_de.get(proveedor.id, []), self
        )
        if not dialogo.exec() or not dialogo.hubo_cambios:
            return
        try:
            self._sesion.fijar_productos_de_proveedor(self.usuario, proveedor.id, dialogo.elegidos)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
        self.recargar(elegir=proveedor.id)
