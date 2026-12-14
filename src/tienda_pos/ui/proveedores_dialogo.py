"""Proveedores (fase 33, D-045): administrarlos y decir de quién viene cada producto.

Un proveedor trae varios productos y un producto puede venir de varios proveedores (lo pidió el
cliente). Hay dos caminos para anotarlo, como con las categorías:

- En el formulario del producto, "Elegir…" marca los proveedores de ese producto.
- En Productos, el botón "Proveedores" administra la lista y agrega o quita un proveedor a todos
  los productos marcados de una vez: el catálogo de la tienda tiene unos mil productos y de a uno
  no lo cargaría nadie.

Desde la fase 34 hay además una pantalla Proveedores (`proveedores_view.py`) con la ficha de
contacto de cada uno y la lista de los productos que trae, que se marcan aquí.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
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
    """La ficha de un proveedor, nuevo o existente: nombre y, opcionales, los datos de contacto
    que salen en el informe de reposición (fase 34)."""

    def __init__(self, padre: QWidget | None = None, proveedor: Proveedor | None = None) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Editar proveedor" if proveedor else "Nuevo proveedor")
        self.setMinimumWidth(520)
        datos = proveedor or Proveedor(nombre="")

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(8)
        columna.addWidget(QLabel("Nombre"))
        self.campo_nombre = QLineEdit(datos.nombre)
        self.campo_nombre.setPlaceholderText("Distribuidora Central")
        self.campo_nombre.setMaxLength(config.PROVEEDOR_LARGO_MAX)
        columna.addWidget(self.campo_nombre)

        fila = QHBoxLayout()
        fila.setSpacing(12)
        mitad = QVBoxLayout()
        mitad.setSpacing(8)
        mitad.addWidget(QLabel("Persona de contacto"))
        self.campo_contacto = QLineEdit(datos.contacto)
        self.campo_contacto.setPlaceholderText("Opcional")
        self.campo_contacto.setMaxLength(config.CONTACTO_LARGO_MAX)
        mitad.addWidget(self.campo_contacto)
        fila.addLayout(mitad, stretch=1)
        mitad = QVBoxLayout()
        mitad.setSpacing(8)
        mitad.addWidget(QLabel("Teléfono"))
        self.campo_telefono = QLineEdit(datos.telefono)
        self.campo_telefono.setPlaceholderText("Opcional")
        self.campo_telefono.setMaxLength(config.TELEFONO_LARGO_MAX)
        mitad.addWidget(self.campo_telefono)
        fila.addLayout(mitad, stretch=1)
        columna.addLayout(fila)

        columna.addWidget(QLabel("Correo"))
        self.campo_correo = QLineEdit(datos.correo)
        self.campo_correo.setPlaceholderText("Opcional")
        self.campo_correo.setMaxLength(config.CORREO_LARGO_MAX)
        columna.addWidget(self.campo_correo)

        columna.addWidget(QLabel("Descripción"))
        self.campo_descripcion = QPlainTextEdit(datos.descripcion)
        self.campo_descripcion.setObjectName("campoDescripcion")
        self.campo_descripcion.setPlaceholderText("Qué trae, qué día pasa, cómo se le paga… (opcional)")
        self.campo_descripcion.setTabChangesFocus(True)
        self.campo_descripcion.setFixedHeight(92)
        columna.addWidget(self.campo_descripcion)

        self.error = QLabel()
        self.error.setObjectName("mensajeError")
        self.error.setWordWrap(True)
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
        """Lo que se ve a simple vista; el resto (correo, largos, repetidos) lo dice el servicio."""
        if not self.nombre:
            self.error.setText("Escriba el nombre del proveedor.")
        elif len(self.descripcion) > config.DESCRIPCION_PROVEEDOR_LARGO_MAX:
            self.error.setText(
                f"La descripción no puede pasar de {config.DESCRIPCION_PROVEEDOR_LARGO_MAX} "
                f"caracteres (tiene {len(self.descripcion)})."
            )
        else:
            self.accept()
            return
        self.error.show()

    @property
    def nombre(self) -> str:
        return " ".join(self.campo_nombre.text().split())

    @property
    def telefono(self) -> str:
        return " ".join(self.campo_telefono.text().split())

    @property
    def contacto(self) -> str:
        return " ".join(self.campo_contacto.text().split())

    @property
    def correo(self) -> str:
        return self.campo_correo.text().strip()

    @property
    def descripcion(self) -> str:
        return self.campo_descripcion.toPlainText().strip()

    @property
    def ficha(self) -> tuple[str, str, str, str, str]:
        """En el orden de `crear_proveedor` y `editar_proveedor`: nombre, teléfono, contacto,
        correo y descripción."""
        return (self.nombre, self.telefono, self.contacto, self.correo, self.descripcion)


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
            nuevo = self._sesion.crear_proveedor(self._usuario, *dialogo.ficha)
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
            self._sesion.editar_proveedor(self._usuario, proveedor.id, *dialogo.ficha)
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


class DialogoProductosDeProveedor(QDialog):
    """Marca qué productos trae un proveedor (fase 34), desde la pantalla Proveedores.

    Es el camino inverso al del formulario del producto: el dueño tiene la lista de un proveedor
    en la mano y marca lo que le compra. La lista es el catálogo activo entero (unos dos mil
    productos), con los que ya trae primero y un buscador por nombre o código.
    """

    def __init__(
        self,
        proveedor: Proveedor,
        productos: list[Producto],
        elegidos: list[int],
        padre: QWidget | None = None,
    ) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle(f"Productos de {proveedor.nombre}")
        self.setMinimumSize(560, 620)
        self._al_abrir = set(elegidos)

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(8)
        titulo = QLabel(f"Productos de {proveedor.nombre}")
        titulo.setObjectName("tituloTarjeta")
        titulo.setWordWrap(True)
        columna.addWidget(titulo)
        ayuda = QLabel("Marque los productos que trae este proveedor. Los que ya trae salen primero.")
        ayuda.setObjectName("subtitulo")
        ayuda.setWordWrap(True)
        columna.addWidget(ayuda)

        self.campo_filtro = QLineEdit()
        self.campo_filtro.setObjectName("campoBusqueda")
        self.campo_filtro.setPlaceholderText("Buscar por nombre o código")
        self.campo_filtro.setClearButtonEnabled(True)
        self.campo_filtro.textChanged.connect(self._filtrar)
        columna.addWidget(self.campo_filtro)

        fila = QHBoxLayout()
        self.casilla_marcados = QCheckBox("Ver solo los marcados")
        self.casilla_marcados.toggled.connect(lambda _m: self._filtrar(self.campo_filtro.text()))
        fila.addWidget(self.casilla_marcados)
        fila.addStretch()
        self.cuenta = QLabel()
        self.cuenta.setObjectName("subtitulo")
        fila.addWidget(self.cuenta)
        columna.addLayout(fila)

        self.lista = QListWidget()
        self.lista.setObjectName("listaProveedores")
        self.lista.setUniformItemSizes(True)
        activos = [p for p in productos if p.id is not None and p.activo]
        orden = sorted(activos, key=lambda p: (p.id not in self._al_abrir, p.nombre.casefold()))
        for producto in orden:
            item = QListWidgetItem(f"{producto.nombre}    ·    {producto.codigo_barras}")
            item.setData(Qt.ItemDataRole.UserRole, producto.id)
            # Lo que se busca, sin mayúsculas, guardado una vez y no en cada tecla.
            item.setData(
                Qt.ItemDataRole.UserRole + 1,
                f"{producto.nombre} {producto.codigo_barras}".casefold(),
            )
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if producto.id in self._al_abrir else Qt.CheckState.Unchecked
            )
            self.lista.addItem(item)
        self.lista.itemChanged.connect(lambda _i: self._contar())
        columna.addWidget(self.lista, stretch=1)

        self.vacio = QLabel("No hay productos en el catálogo.")
        self.vacio.setObjectName("subtitulo")
        self.vacio.setVisible(not activos)
        columna.addWidget(self.vacio)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        guardar = botones.button(QDialogButtonBox.StandardButton.Save)
        guardar.setText("Guardar")
        guardar.setObjectName("botonAccion")
        guardar.setAutoDefault(False)
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)
        self._contar()
        self.campo_filtro.setFocus()

    def _filtrar(self, texto: str) -> None:
        palabras = texto.casefold().split()
        solo_marcados = self.casilla_marcados.isChecked()
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            buscable = item.data(Qt.ItemDataRole.UserRole + 1)
            visible = all(p in buscable for p in palabras)
            if solo_marcados:
                visible = visible and item.checkState() == Qt.CheckState.Checked
            item.setHidden(not visible)

    def _contar(self) -> None:
        cuantos = len(self.elegidos)
        self.cuenta.setText("1 marcado" if cuantos == 1 else f"{cuantos} marcados")

    @property
    def elegidos(self) -> list[int]:
        return [
            self.lista.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.lista.count())
            if self.lista.item(i).checkState() == Qt.CheckState.Checked
        ]

    @property
    def hubo_cambios(self) -> bool:
        return set(self.elegidos) != self._al_abrir
