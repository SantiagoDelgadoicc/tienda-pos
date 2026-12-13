"""Proveedores (fase 33, D-045): administrarlos y decir de quién viene cada producto.

Un proveedor trae varios productos y un producto puede venir de varios proveedores (lo pidió el
cliente). Hay dos caminos para anotarlo, como con las categorías:

- En el formulario del producto, "Elegir…" marca los proveedores de ese producto.
- En Productos, el botón "Proveedores" administra la lista (nombre y teléfono) y agrega o quita un
  proveedor a todos los productos marcados de una vez: el catálogo de la tienda tiene unos mil
  productos y de a uno no lo cargaría nadie.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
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

from .. import config
from ..domain.errors import ErrorDominio
from ..domain.models import Producto, Proveedor, Usuario
from ..red.sesion import Sesion
from . import dialogos, movimiento, tablas


def nombres_de(proveedores: list[Proveedor], ids: list[int]) -> list[str]:
    """Los nombres de esos ids, en el orden de la lista (alfabético)."""
    elegidos = set(ids)
    return [p.nombre for p in proveedores if p.id in elegidos]


class DialogoDatosProveedor(QDialog):
    """Nombre y teléfono de un proveedor, nuevo o existente."""

    def __init__(self, padre: QWidget | None = None, proveedor: Proveedor | None = None) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Editar proveedor" if proveedor else "Nuevo proveedor")
        self.setMinimumWidth(400)

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(8)
        columna.addWidget(QLabel("Nombre"))
        self.campo_nombre = QLineEdit(proveedor.nombre if proveedor else "")
        self.campo_nombre.setMaxLength(config.PROVEEDOR_LARGO_MAX)
        columna.addWidget(self.campo_nombre)
        columna.addWidget(QLabel("Teléfono"))
        self.campo_telefono = QLineEdit(proveedor.telefono if proveedor else "")
        self.campo_telefono.setMaxLength(config.TELEFONO_LARGO_MAX)
        columna.addWidget(self.campo_telefono)

        self.error = QLabel()
        self.error.setObjectName("mensajeError")
        self.error.hide()
        columna.addWidget(self.error)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        guardar = botones.button(QDialogButtonBox.StandardButton.Save)
        guardar.setText("Guardar")
        guardar.setObjectName("botonAccion")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self._validar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)
        self.campo_nombre.setFocus()

    def _validar(self) -> None:
        if not self.nombre:
            self.error.setText("Escriba el nombre del proveedor.")
            self.error.show()
            return
        self.accept()

    @property
    def nombre(self) -> str:
        return " ".join(self.campo_nombre.text().split())

    @property
    def telefono(self) -> str:
        return " ".join(self.campo_telefono.text().split())


class DialogoElegirProveedores(QDialog):
    """Marca los proveedores de un producto, desde su formulario.

    `crear` da de alta uno nuevo sin salir de aquí (devuelve None si falló y ya avisó): quien
    carga un producto nuevo suele tener la factura del proveedor en la mano.
    """

    def __init__(
        self,
        proveedores: list[Proveedor],
        elegidos: list[int],
        crear: Callable[[str], Proveedor | None] | None = None,
        padre: QWidget | None = None,
    ) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Proveedores del producto")
        self.setMinimumWidth(460)
        self.setMinimumHeight(440)
        self._proveedores = list(proveedores)
        self._crear = crear

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(8)
        ayuda = QLabel("Marque de quién viene. Puede ser más de uno.")
        ayuda.setObjectName("subtitulo")
        ayuda.setWordWrap(True)
        columna.addWidget(ayuda)

        self.campo_filtro = QLineEdit()
        self.campo_filtro.setPlaceholderText("Buscar o escribir uno nuevo")
        self.campo_filtro.setClearButtonEnabled(True)
        self.campo_filtro.textChanged.connect(self._filtrar)
        self.campo_filtro.returnPressed.connect(self._crear_desde_filtro)
        columna.addWidget(self.campo_filtro)

        self.lista = QListWidget()
        self.lista.setObjectName("listaProveedores")
        columna.addWidget(self.lista, stretch=1)
        for proveedor in self._proveedores:
            self._agregar_item(proveedor, proveedor.id in set(elegidos))

        self.boton_nuevo = QPushButton("Agregar proveedor nuevo")
        self.boton_nuevo.clicked.connect(self._crear_desde_filtro)
        self.boton_nuevo.setVisible(False)
        self.boton_nuevo.setEnabled(crear is not None)
        columna.addWidget(self.boton_nuevo)

        self.vacio = QLabel("Todavía no hay proveedores. Escriba el nombre arriba para agregar uno.")
        self.vacio.setObjectName("subtitulo")
        self.vacio.setWordWrap(True)
        self.vacio.setVisible(not self._proveedores)
        columna.addWidget(self.vacio)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        listo = botones.button(QDialogButtonBox.StandardButton.Ok)
        listo.setText("Listo")
        listo.setObjectName("botonAccion")
        # Enter en el buscador crea; no debe cerrar el diálogo.
        listo.setAutoDefault(False)
        listo.setDefault(False)
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)
        self.campo_filtro.setFocus()

    def _agregar_item(self, proveedor: Proveedor, marcado: bool) -> QListWidgetItem:
        item = QListWidgetItem(proveedor.nombre)
        item.setData(Qt.ItemDataRole.UserRole, proveedor.id)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if marcado else Qt.CheckState.Unchecked)
        self.lista.addItem(item)
        return item

    def _filtrar(self, texto: str) -> None:
        buscado = texto.strip().casefold()
        exacto = False
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            nombre = item.text().casefold()
            item.setHidden(bool(buscado) and buscado not in nombre)
            exacto = exacto or nombre == " ".join(buscado.split())
        self.boton_nuevo.setVisible(bool(buscado) and not exacto)
        if buscado and not exacto:
            nombre = " ".join(texto.split())
            corto = nombre if len(nombre) <= 24 else nombre[:23] + "…"
            self.boton_nuevo.setText(f"Agregar «{corto}» como nuevo")

    def _crear_desde_filtro(self) -> None:
        nombre = " ".join(self.campo_filtro.text().split())
        if not nombre or self._crear is None:
            return
        existente = next(
            (p for p in self._proveedores if p.nombre.casefold() == nombre.casefold()), None
        )
        if existente is not None:
            # Enter sobre uno que ya existe lo marca, que es lo que se quería.
            for i in range(self.lista.count()):
                item = self.lista.item(i)
                if item.data(Qt.ItemDataRole.UserRole) == existente.id:
                    item.setCheckState(Qt.CheckState.Checked)
            self.campo_filtro.clear()
            return
        nuevo = self._crear(nombre)
        if nuevo is None:
            return
        self._proveedores.append(nuevo)
        self._agregar_item(nuevo, True)
        self.vacio.hide()
        self.campo_filtro.clear()

    @property
    def proveedores(self) -> list[Proveedor]:
        """La lista, con los que se crearon aquí."""
        return self._proveedores

    @property
    def elegidos(self) -> list[int]:
        return [
            self.lista.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.lista.count())
            if self.lista.item(i).checkState() == Qt.CheckState.Checked
        ]


class DialogoProveedores(QDialog):
    """La lista de proveedores: crear, editar, borrar, y ponérselos a los productos marcados."""

    _COLUMNAS = ("Proveedor", "Teléfono", "Productos")

    def __init__(
        self,
        sesion: Sesion,
        usuario: Usuario | None,
        marcados: list[Producto],
        padre: QWidget | None = None,
    ) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Proveedores")
        self.setMinimumSize(560, 480)
        self._sesion = sesion
        self._usuario = usuario
        self._marcados = [p for p in marcados if p.id is not None]
        self._proveedores: list[Proveedor] = []
        #: Si cambió algo: la pantalla Productos tiene que recargar.
        self.hubo_cambios = False

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(10)
        titulo = QLabel("Proveedores")
        titulo.setObjectName("tituloTarjeta")
        columna.addWidget(titulo)

        self.tabla = QTableWidget(0, len(self._COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(self._COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.doubleClicked.connect(self.editar)
        self.tabla.itemSelectionChanged.connect(self._habilitar)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cabecera.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        cabecera.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        tablas.alinear_cabeceras(self.tabla, (tablas.IZQUIERDA, tablas.IZQUIERDA, tablas.CENTRO))
        columna.addWidget(self.tabla, stretch=1)

        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.boton_nuevo = QPushButton("Nuevo proveedor")
        self.boton_nuevo.clicked.connect(self.crear)
        fila.addWidget(self.boton_nuevo)
        self.boton_editar = QPushButton("Editar")
        self.boton_editar.clicked.connect(self.editar)
        fila.addWidget(self.boton_editar)
        fila.addStretch()
        self.boton_borrar = QPushButton("Borrar")
        self.boton_borrar.setObjectName("botonPeligro")
        self.boton_borrar.clicked.connect(self.borrar)
        fila.addWidget(self.boton_borrar)
        columna.addLayout(fila)

        # Con productos marcados en la lista, ponerles o quitarles el proveedor elegido.
        cantidad = len(self._marcados)
        self.rotulo_marcados = QLabel(
            "Producto marcado: " + self._marcados[0].nombre
            if cantidad == 1
            else f"{cantidad} productos marcados en la lista"
        )
        self.rotulo_marcados.setObjectName("subtitulo")
        self.rotulo_marcados.setWordWrap(True)
        columna.addWidget(self.rotulo_marcados)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.boton_agregar = QPushButton("Agregar a los marcados" if cantidad != 1 else "Agregar al marcado")
        self.boton_agregar.setObjectName("botonAccion")
        self.boton_agregar.clicked.connect(lambda: self._vincular(quitar=False))
        fila.addWidget(self.boton_agregar)
        self.boton_quitar = QPushButton("Quitar de los marcados" if cantidad != 1 else "Quitar del marcado")
        self.boton_quitar.clicked.connect(lambda: self._vincular(quitar=True))
        fila.addWidget(self.boton_quitar)
        fila.addStretch()
        columna.addLayout(fila)
        for widget in (self.rotulo_marcados, self.boton_agregar, self.boton_quitar):
            widget.setVisible(cantidad > 0)

        self.aviso = QLabel()
        self.aviso.setObjectName("subtitulo")
        self.aviso.setWordWrap(True)
        columna.addWidget(self.aviso)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones.button(QDialogButtonBox.StandardButton.Close).setText("Cerrar")
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

        self.recargar()

    # ------------------------------------------------------------------ datos

    def recargar(self, elegir: int | None = None) -> None:
        elegido = elegir if elegir is not None else self._id_elegido()
        try:
            self._proveedores = self._sesion.listar_proveedores()
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        with tablas.rellenar(self.tabla, len(self._proveedores)):
            for fila, proveedor in enumerate(self._proveedores):
                self.tabla.setItem(fila, 0, QTableWidgetItem(proveedor.nombre))
                self.tabla.setItem(fila, 1, QTableWidgetItem(proveedor.telefono))
                cuantos = QTableWidgetItem(str(proveedor.productos))
                cuantos.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabla.setItem(fila, 2, cuantos)
        for fila, proveedor in enumerate(self._proveedores):
            if proveedor.id == elegido:
                self.tabla.selectRow(fila)
                break
        else:
            if self._proveedores:
                self.tabla.selectRow(0)
        self._habilitar()

    def _id_elegido(self) -> int | None:
        proveedor = self.elegido()
        return proveedor.id if proveedor else None

    def elegido(self) -> Proveedor | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        fila = filas[0].row()
        return self._proveedores[fila] if 0 <= fila < len(self._proveedores) else None

    def _habilitar(self) -> None:
        hay = self.elegido() is not None
        for boton in (self.boton_editar, self.boton_borrar, self.boton_agregar, self.boton_quitar):
            boton.setEnabled(hay)

    # ------------------------------------------------------------------ acciones

    def crear(self) -> None:
        dialogo = DialogoDatosProveedor(self)
        if not dialogo.exec():
            return
        try:
            nuevo = self._sesion.crear_proveedor(self._usuario, dialogo.nombre, dialogo.telefono)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self.hubo_cambios = True
        self.aviso.setText(f"Se agregó «{nuevo.nombre}».")
        self.recargar(elegir=nuevo.id)

    def editar(self) -> None:
        proveedor = self.elegido()
        if proveedor is None:
            return
        dialogo = DialogoDatosProveedor(self, proveedor)
        if not dialogo.exec():
            return
        try:
            self._sesion.editar_proveedor(
                self._usuario, proveedor.id, dialogo.nombre, dialogo.telefono
            )
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self.hubo_cambios = True
        self.recargar(elegir=proveedor.id)

    def borrar(self) -> None:
        proveedor = self.elegido()
        if proveedor is None or not dialogos.confirmar(
            self,
            "Borrar proveedor",
            f"«{proveedor.nombre}» trae {proveedor.productos} producto(s).\n\n"
            "Esos productos se quedan, sin este proveedor; no se borra ninguno.\n\n¿Borrarlo?",
            texto_si="Sí, borrarlo",
        ):
            return
        try:
            self._sesion.eliminar_proveedor(self._usuario, proveedor.id)
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self.hubo_cambios = True
        self.aviso.setText(f"Se borró «{proveedor.nombre}».")
        self.recargar()

    def _vincular(self, quitar: bool) -> None:
        proveedor = self.elegido()
        if proveedor is None or not self._marcados:
            return
        try:
            self._sesion.vincular_proveedor(
                self._usuario, [p.id for p in self._marcados], proveedor.id, quitar=quitar
            )
        except ErrorDominio as error:
            dialogos.mostrar_error(self, str(error))
            return
        self.hubo_cambios = True
        cantidad = len(self._marcados)
        productos = "1 producto" if cantidad == 1 else f"{cantidad} productos"
        self.aviso.setText(
            f"Se quitó «{proveedor.nombre}» de {productos}."
            if quitar
            else f"«{proveedor.nombre}» quedó como proveedor de {productos}."
        )
        self.recargar(elegir=proveedor.id)
