"""Diálogos comunes.

Se centralizan aquí para que todos los mensajes del sistema se vean y se comporten igual, y
para que ninguna pantalla invente su propia forma de dar una mala noticia.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import NOMBRE_COMERCIAL
from . import movimiento


def ejecutar_y_soltar(dialogo: QDialog) -> int:
    """Abre una ventana modal y, al cerrarse, la entrega a Qt para que la destruya.

    Sin esto, una ventana creada con la pantalla como madre queda viva y oculta hasta cerrar el
    programa, con su fundido enganchado (`movimiento.aparecer_al_abrir`). Con el vuelto en cada
    venta en efectivo (fase 25) eran cientos por caja y por día. Solo sirve para ventanas cuyo
    resultado se lee antes de soltarlas o que lo guardan en Python, no en sus campos.
    """
    try:
        return dialogo.exec()
    finally:
        dialogo.deleteLater()


def mostrar_error(padre: QWidget | None, mensaje: str, titulo: str = "No se pudo continuar") -> None:
    """Error previsible: el usuario hizo algo que no corresponde."""
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Icon.Warning)
    caja.setWindowTitle(titulo)
    caja.setText(mensaje)
    caja.setStandardButtons(QMessageBox.StandardButton.Ok)
    caja.button(QMessageBox.StandardButton.Ok).setText("Entendido")
    movimiento.aparecer_al_abrir(caja)
    ejecutar_y_soltar(caja)


def mostrar_info(padre: QWidget | None, mensaje: str, titulo: str = NOMBRE_COMERCIAL) -> None:
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Icon.Information)
    caja.setWindowTitle(titulo)
    caja.setText(mensaje)
    caja.setStandardButtons(QMessageBox.StandardButton.Ok)
    caja.button(QMessageBox.StandardButton.Ok).setText("Aceptar")
    movimiento.aparecer_al_abrir(caja)
    ejecutar_y_soltar(caja)


def confirmar(padre: QWidget | None, titulo: str, mensaje: str, texto_si: str = "Sí") -> bool:
    """Pregunta de sí o no. El botón por defecto es siempre el que no destruye nada."""
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Icon.Question)
    caja.setWindowTitle(titulo)
    caja.setText(mensaje)
    caja.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    caja.button(QMessageBox.StandardButton.Yes).setText(texto_si)
    caja.button(QMessageBox.StandardButton.No).setText("Cancelar")
    caja.setDefaultButton(QMessageBox.StandardButton.No)
    movimiento.aparecer_al_abrir(caja)
    return ejecutar_y_soltar(caja) == QMessageBox.StandardButton.Yes


class DialogoCodigoNoEncontrado(QDialog):
    """Se muestra cuando se escanea un código que no está en el catálogo.

    Es el error más frecuente en la vida real de una caja, así que merece un diálogo propio
    en lugar de un mensaje genérico: muestra el código leído en grande (para poder dictarlo
    o anotarlo), explica qué se hizo con él y ofrece la salida útil, que es buscar el
    producto por su nombre.

    El resultado se consulta con `buscar_por_nombre` después de cerrar.
    """

    def __init__(self, codigo: str, padre: QWidget | None = None) -> None:
        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Producto no encontrado")
        self.setMinimumWidth(460)
        self.buscar_por_nombre = False

        disposicion = QVBoxLayout(self)
        disposicion.setContentsMargins(24, 24, 24, 20)
        disposicion.setSpacing(14)

        titulo = QLabel("Este producto no está en el catálogo")
        titulo.setObjectName("tituloPantalla")
        disposicion.addWidget(titulo)

        etiqueta_codigo = QLabel(codigo)
        # El color sale de la hoja de estilos y no de aquí: si se escribiera a mano, el
        # tema oscuro seguiría pintando este recuadro con los colores del claro.
        etiqueta_codigo.setObjectName("codigoNoEncontrado")
        etiqueta_codigo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        etiqueta_codigo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        disposicion.addWidget(etiqueta_codigo)

        explicacion = QLabel(
            "Cárguelo en Productos.\n\nSi el producto existe pero su código está dañado, "
            "búsquelo por su nombre."
        )
        explicacion.setWordWrap(True)
        explicacion.setObjectName("subtitulo")
        disposicion.addWidget(explicacion)

        botones = QHBoxLayout()
        botones.addStretch()

        boton_buscar = QPushButton("Buscar por nombre")
        boton_buscar.clicked.connect(self._buscar)
        botones.addWidget(boton_buscar)

        boton_cerrar = QPushButton("Continuar")
        boton_cerrar.setObjectName("botonAccion")
        boton_cerrar.setDefault(True)
        boton_cerrar.clicked.connect(self.accept)
        botones.addWidget(boton_cerrar)

        disposicion.addLayout(botones)

    def _buscar(self) -> None:
        self.buscar_por_nombre = True
        self.accept()


class DialogoTexto(QDialog):
    """Pide un dato corto: un monto, un porcentaje, una cantidad.

    Existe en lugar de QInputDialog porque este hereda la hoja de estilos y permite mostrar
    una explicación bajo el campo, que es donde se avisa de los límites del valor.
    """

    def __init__(
        self,
        titulo: str,
        etiqueta: str,
        padre: QWidget | None = None,
        ayuda: str = "",
        valor_inicial: str = "",
        texto_aceptar: str = "Aceptar",
    ) -> None:
        from PySide6.QtWidgets import QLineEdit

        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle(titulo)
        self.setMinimumWidth(380)

        disposicion = QVBoxLayout(self)
        disposicion.setContentsMargins(24, 24, 24, 20)
        disposicion.setSpacing(12)

        disposicion.addWidget(QLabel(etiqueta))

        self.campo = QLineEdit(valor_inicial)
        self.campo.selectAll()
        disposicion.addWidget(self.campo)

        if ayuda:
            nota = QLabel(ayuda)
            nota.setObjectName("subtitulo")
            nota.setWordWrap(True)
            disposicion.addWidget(nota)

        self.error = QLabel()
        self.error.setObjectName("mensajeError")
        self.error.setWordWrap(True)
        self.error.hide()
        disposicion.addWidget(self.error)

        caja = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        caja.button(QDialogButtonBox.StandardButton.Ok).setText(texto_aceptar)
        caja.button(QDialogButtonBox.StandardButton.Ok).setObjectName("botonAccion")
        caja.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        caja.accepted.connect(self.accept)
        caja.rejected.connect(self.reject)
        disposicion.addWidget(caja)

    @property
    def texto(self) -> str:
        return self.campo.text().strip()

    def fallar(self, mensaje: str) -> None:
        self.error.setText(mensaje)
        self.error.show()


class DialogoEntero(DialogoTexto):
    """Pide un número entero entre dos topes. Solo acepta cifras: no hay flechas de subir y
    bajar, que en el diálogo de Qt cortaban el número con la letra grande de la tienda."""

    def __init__(
        self,
        titulo: str,
        etiqueta: str,
        valor: int,
        minimo: int,
        maximo: int,
        padre: QWidget | None = None,
        ayuda: str = "",
        texto_aceptar: str = "Aceptar",
    ) -> None:
        from PySide6.QtGui import QIntValidator

        super().__init__(titulo, etiqueta, padre, ayuda, str(valor), texto_aceptar)
        self._minimo, self._maximo = minimo, maximo
        self.campo.setValidator(QIntValidator(minimo, maximo, self.campo))
        self.campo.setMaxLength(len(str(maximo)))

    def accept(self) -> None:  # noqa: D102 - comprueba antes de cerrar
        if self.valor is None:
            self.fallar(f"Escriba un número entre {self._minimo} y {self._maximo}.")
            return
        super().accept()

    @property
    def valor(self) -> int | None:
        texto = self.texto
        if not texto.isdigit():
            return None
        numero = int(texto)
        return numero if self._minimo <= numero <= self._maximo else None


def pedir_texto(
    padre: QWidget | None, titulo: str, etiqueta: str, valor: str = "", ayuda: str = ""
) -> str | None:
    """Un texto corto, o None si se canceló. Para no usar QInputDialog, que no toma el estilo."""
    dialogo = DialogoTexto(titulo, etiqueta, padre, ayuda, valor)
    return dialogo.texto if dialogo.exec() else None


def pedir_entero(
    padre: QWidget | None,
    titulo: str,
    etiqueta: str,
    valor: int,
    minimo: int,
    maximo: int,
    ayuda: str = "",
    texto_aceptar: str = "Aceptar",
) -> int | None:
    """Un entero entre `minimo` y `maximo`, o None si se canceló."""
    dialogo = DialogoEntero(titulo, etiqueta, valor, minimo, maximo, padre, ayuda, texto_aceptar)
    return dialogo.valor if dialogo.exec() else None


#: Ámbitos posibles de un descuento.
AMBITO_VENTA = "venta"
AMBITO_PRODUCTO = "producto"


class DialogoDescuento(QDialog):
    """Pide un descuento por monto fijo o por porcentaje, y sobre qué se aplica.

    Se ofrecen las dos formas de calcularlo porque en una tienda pequena conviven: "te dejo
    en cinco mil" (monto) y "te hago el diez por ciento" (porcentaje). Obligar a convertir
    mentalmente una en la otra delante del cliente es pedir errores.

    Y se ofrecen los dos ámbitos por el mismo motivo: el descuento del pan del día anterior
    es del pan, no de la compra entera, y aplicarlo al total daría el importe correcto hoy
    pero una venta imposible de explicar mañana.

    Tras cerrar se consultan `ambito`, `quitar`, `es_porcentaje` y `valor`.
    """

    def __init__(
        self,
        subtotal_clp: int,
        padre: QWidget | None = None,
        linea=None,
    ) -> None:
        from PySide6.QtWidgets import QLineEdit, QRadioButton

        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Descuento")
        self.setMinimumWidth(430)
        self._subtotal = subtotal_clp
        self._linea = linea
        self.quitar = False

        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 24, 26, 20)
        columna.setSpacing(10)

        titulo = QLabel("Aplicar descuento")
        titulo.setObjectName("tituloPantalla")
        columna.addWidget(titulo)

        # ------------------------------------------------------------ ámbito
        self.opcion_venta = QRadioButton("A toda la venta")
        self.opcion_venta.setChecked(True)
        columna.addWidget(self.opcion_venta)

        self.opcion_producto = QRadioButton(self._texto_opcion_producto())
        # Sin línea seleccionada no hay producto al que aplicar nada. Se deja visible y
        # deshabilitada, y no oculta, para que se vea que la opción existe.
        self.opcion_producto.setEnabled(linea is not None)
        columna.addWidget(self.opcion_producto)

        self.opcion_venta.toggled.connect(self._actualizar_base)
        columna.addSpacing(4)

        self.etiqueta_base = QLabel()
        self.etiqueta_base.setObjectName("subtitulo")
        columna.addWidget(self.etiqueta_base)

        # ------------------------------------------------------------ forma de cálculo
        self.opcion_monto = QRadioButton("Descontar un monto en pesos")
        self.opcion_monto.setChecked(True)
        self.opcion_porcentaje = QRadioButton("Descontar un porcentaje")
        columna.addWidget(self.opcion_monto)
        columna.addWidget(self.opcion_porcentaje)

        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Por ejemplo: 500")
        self.campo.returnPressed.connect(self._validar)
        columna.addWidget(self.campo)

        self.error = QLabel()
        self.error.setObjectName("mensajeError")
        self.error.setWordWrap(True)
        self.error.hide()
        columna.addWidget(self.error)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Aplicar")
        botones.button(QDialogButtonBox.StandardButton.Ok).setObjectName("botonAccion")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        quitar = botones.addButton("Quitar descuento", QDialogButtonBox.ButtonRole.ResetRole)
        quitar.setToolTip("Quita el descuento del ámbito seleccionado arriba.")
        quitar.clicked.connect(self._quitar)
        botones.accepted.connect(self._validar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

        self._actualizar_base()
        self.campo.setFocus()

    # ------------------------------------------------------------------ ayuda interna

    def _texto_opcion_producto(self) -> str:
        if self._linea is None:
            return "Solo a un producto  (seleccione antes una línea del carrito)"
        if self._linea.gramos is not None:
            # Por peso (D-037): su "1 unidad" no significa nada; lo que se descuenta son gramos.
            from ..utils.money import formatear_peso

            return f"Solo a {self._linea.nombre}  ({formatear_peso(self._linea.gramos)})"
        unidades = "unidad" if self._linea.cantidad == 1 else "unidades"
        return f"Solo a {self._linea.nombre}  ({self._linea.cantidad} {unidades})"

    def _actualizar_base(self) -> None:
        """Mantiene a la vista el importe sobre el que se calculará el descuento."""
        from ..utils.money import formatear_clp

        if self.ambito == AMBITO_PRODUCTO:
            self.etiqueta_base.setText(
                f"Importe de la línea: {formatear_clp(self.base_clp)}"
            )
        else:
            self.etiqueta_base.setText(
                f"Subtotal de la venta: {formatear_clp(self.base_clp)}"
            )
        self.error.hide()

    def _quitar(self) -> None:
        self.quitar = True
        self.accept()

    def _validar(self) -> None:
        from ..utils.money import parsear_clp

        texto = self.campo.text().strip().replace("%", "")
        if not texto:
            self.error.setText("Escriba el descuento.")
            self.error.show()
            return

        if self.opcion_porcentaje.isChecked():
            try:
                valor = float(texto.replace(",", "."))
            except ValueError:
                self.error.setText("El porcentaje debe ser un numero, por ejemplo 10.")
                self.error.show()
                return
            if not 0 <= valor <= 100:
                self.error.setText("El porcentaje debe estar entre 0 y 100.")
                self.error.show()
                return
        else:
            try:
                valor = parsear_clp(texto)
            except ValueError:
                self.error.setText("El monto debe ser un numero, por ejemplo 500.")
                self.error.show()
                return
            if valor < 0:
                self.error.setText("El descuento no puede ser negativo.")
                self.error.show()
                return
            if valor > self.base_clp:
                self.error.setText(
                    "El descuento no puede superar el importe de esa línea."
                    if self.ambito == AMBITO_PRODUCTO
                    else "El descuento no puede superar el total de la venta."
                )
                self.error.show()
                return

        self._valor = valor
        self.accept()

    # ------------------------------------------------------------------ resultado

    @property
    def ambito(self) -> str:
        return AMBITO_PRODUCTO if self.opcion_producto.isChecked() else AMBITO_VENTA

    @property
    def base_clp(self) -> int:
        """Importe contra el que se valida el monto, según el ámbito elegido."""
        if self.ambito == AMBITO_PRODUCTO and self._linea is not None:
            return self._linea.subtotal_clp
        return self._subtotal

    @property
    def es_porcentaje(self) -> bool:
        return self.opcion_porcentaje.isChecked()

    @property
    def valor(self) -> float:
        return getattr(self, "_valor", 0)


class DialogoPeso(QDialog):
    """Pide los gramos de un producto por peso (D-037) y enseña el precio mientras se teclean.

    Se ve el precio antes de aceptar porque es lo que el cajero le dice al cliente: "son 350
    gramos, $2.797". Solo admite gramos enteros, que es como marca la balanza, y avisa del tope
    en lugar de aceptar un cero de más. Tras cerrar con Aceptar, `gramos` tiene el peso.

    Desde la fase 27 también se puede escribir **el monto**, al lado: el cliente pide "deme
    $2.000 de marraqueta" y el programa dice cuántos gramos son. Los dos campos se llenan el uno
    al otro. Si lo último que se escribió fue el monto, **se cobra ese monto justo** y los gramos
    van al gramo más cercano: la fracción de gramo no le importa al cliente. Tras cerrar con
    Aceptar, `monto` tiene lo pedido, o None si se escribieron los gramos.
    """

    def __init__(
        self,
        nombre: str,
        precio_kilo_clp: int,
        padre: QWidget | None = None,
        gramos_iniciales: int | None = None,
        monto_inicial: int | None = None,
    ) -> None:
        from PySide6.QtGui import QIntValidator
        from PySide6.QtWidgets import QLineEdit

        from ..config import GRAMOS_MAX_POR_LINEA
        from ..utils.money import (
            formatear_clp,
            formatear_peso,
            gramos_por_monto,
            parsear_clp,
            precio_por_gramos,
        )

        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Peso del producto")
        self.setMinimumWidth(400)
        self._precio_kilo = precio_kilo_clp
        self._tope = GRAMOS_MAX_POR_LINEA
        self._formatear_clp = formatear_clp
        self._formatear_peso = formatear_peso
        self._precio_por_gramos = precio_por_gramos
        self._gramos_por_monto = gramos_por_monto
        self._parsear_clp = parsear_clp
        # Lo que pidió el cliente en pesos, si lo último que se escribió fue el monto.
        self._monto_pedido: int | None = None
        self._monto_invalido = False
        # Mientras un campo llena al otro, el otro no contesta: si no, se persiguen.
        self._llenando = False
        self.gramos: int | None = None
        self.monto: int | None = None

        disposicion = QVBoxLayout(self)
        disposicion.setContentsMargins(24, 24, 24, 20)
        disposicion.setSpacing(10)

        titulo = QLabel(nombre)
        titulo.setObjectName("tituloPantalla")
        titulo.setWordWrap(True)
        disposicion.addWidget(titulo)
        precio = QLabel(f"{formatear_clp(precio_kilo_clp)} el kilo")
        precio.setObjectName("subtitulo")
        disposicion.addWidget(precio)

        campos = QHBoxLayout()
        campos.setSpacing(16)
        columna_gramos = QVBoxLayout()
        columna_gramos.addWidget(QLabel("Peso en gramos"))
        self.campo = QLineEdit("" if gramos_iniciales is None else str(gramos_iniciales))
        self.campo.setValidator(QIntValidator(0, 10 * GRAMOS_MAX_POR_LINEA, self))
        self.campo.setPlaceholderText("Por ejemplo: 350")
        self.campo.selectAll()
        self.campo.textChanged.connect(self._gramos_escritos)
        columna_gramos.addWidget(self.campo)
        campos.addLayout(columna_gramos, 1)

        columna_pesos = QVBoxLayout()
        columna_pesos.addWidget(QLabel("En pesos"))
        self.campo_pesos = QLineEdit()
        self.campo_pesos.setPlaceholderText("Por ejemplo: 2.000")
        self.campo_pesos.setMaxLength(12)
        self.campo_pesos.textChanged.connect(self._pesos_escritos)
        # Un producto a $0 el kilo no tiene peso para ningún monto.
        self.campo_pesos.setEnabled(precio_kilo_clp > 0)
        columna_pesos.addWidget(self.campo_pesos)
        campos.addLayout(columna_pesos, 1)
        disposicion.addLayout(campos)

        self.vista = QLabel()
        self.vista.setObjectName("valorSubtotal")
        disposicion.addWidget(self.vista)
        self.error = QLabel()
        self.error.setObjectName("mensajeError")
        self.error.setWordWrap(True)
        self.error.hide()  # su estilo lleva fondo: vacío se vería como un recuadro sin motivo
        disposicion.addWidget(self.error)

        caja = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._aceptar = caja.button(QDialogButtonBox.StandardButton.Ok)
        self._aceptar.setText("Agregar" if gramos_iniciales is None else "Cambiar")
        self._aceptar.setObjectName("botonAccion")
        caja.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        caja.accepted.connect(self._confirmar)
        caja.rejected.connect(self.reject)
        disposicion.addWidget(caja)
        if monto_inicial is not None and precio_kilo_clp > 0:
            # Volver a pesar una línea pedida por monto: se ve el monto, no solo sus gramos.
            self.campo_pesos.setText(formatear_clp(monto_inicial, False))
            self.campo_pesos.selectAll()
        else:
            self._gramos_escritos()

    def _leer(self) -> int | None:
        texto = self.campo.text().strip()
        return int(texto) if texto.isdigit() else None

    def _gramos_escritos(self, _texto: str = "") -> None:
        """Se teclearon gramos: el monto pasa a ser lo que cuestan."""
        if self._llenando:
            return
        self._monto_pedido = None
        self._monto_invalido = False
        gramos = self._leer()
        precio = ""
        if gramos is not None and 0 < gramos <= self._tope:
            precio = self._formatear_clp(self._precio_por_gramos(self._precio_kilo, gramos), False)
        self._llenando = True
        try:
            self.campo_pesos.setText(precio)
        finally:
            self._llenando = False
        self._actualizar()

    def _pesos_escritos(self, texto: str) -> None:
        """Se tecleó un monto: los gramos pasan a ser los que corresponden (fase 27)."""
        if self._llenando:
            return
        self._monto_pedido = None
        self._monto_invalido = False
        if texto.strip():
            try:
                self._monto_pedido = self._parsear_clp(texto)
            except ValueError:
                self._monto_invalido = True
            if self._monto_pedido is not None and self._monto_pedido < 0:
                self._monto_pedido, self._monto_invalido = None, True
        gramos = (
            self._gramos_por_monto(self._precio_kilo, self._monto_pedido)
            if self._monto_pedido
            else 0
        )
        self._llenando = True
        try:
            self.campo.setText(str(gramos) if gramos > 0 else "")
        finally:
            self._llenando = False
        self._actualizar()

    def _actualizar(self) -> None:
        gramos = self._leer()
        self.error.clear()
        self.error.hide()
        if self._monto_invalido:
            self.vista.setText(" ")
            self.error.setText("Escriba el monto en pesos, por ejemplo 2.000.")
            self.error.show()
            self._aceptar.setEnabled(False)
            return
        if gramos is None or gramos <= 0:
            self.vista.setText(" ")
            self._aceptar.setEnabled(False)
            return
        if gramos > self._tope:
            self.vista.setText(" ")
            self.error.setText(f"El máximo es {self._tope // 1000} kg. Revise el peso.")
            self.error.show()
            self._aceptar.setEnabled(False)
            return
        precio = (
            self._monto_pedido
            if self._monto_pedido is not None
            else self._precio_por_gramos(self._precio_kilo, gramos)
        )
        self.vista.setText(f"{self._formatear_peso(gramos)}  ·  {self._formatear_clp(precio)}")
        self._aceptar.setEnabled(True)

    def _confirmar(self) -> None:
        gramos = self._leer()
        if gramos is None or not 0 < gramos <= self._tope:
            return
        if self._monto_invalido:
            return
        self.gramos = gramos
        self.monto = self._monto_pedido
        self.accept()

    def pedir(self) -> tuple[int, int | None] | None:
        """Abre el diálogo. Devuelve los gramos y el monto pedido (None si se pesó), o None si
        se canceló."""
        return (self.gramos, self.monto) if ejecutar_y_soltar(self) and self.gramos else None


class DialogoVuelto(QDialog):
    """Pago en efectivo: con cuánto paga el cliente y cuánto vuelto hay que darle (fase 25).

    Lo pidió el cliente el 2026-10-10 (D-039). Reemplaza a la confirmación de cobro cuando se paga
    en efectivo: ya es una confirmación, y dos ventanas seguidas por venta serían una de más.

    Enter con el campo vacío es **pago justo**, que es lo más frecuente y no debería costar
    teclear el total. El vuelto se ve mientras se escribe, en grande, porque es lo que el cajero
    cuenta en la mano. Tras cerrar con Cobrar, `recibido` tiene el monto, o None si fue justo.
    """

    def __init__(
        self, total_clp: int, padre: QWidget | None = None, recibido_inicial: int | None = None
    ) -> None:
        from PySide6.QtWidgets import QLineEdit

        from ..domain.errors import DatosInvalidos
        from ..services.venta import VUELTO_PARA_REVISAR_CLP, calcular_vuelto
        from ..utils.money import formatear_clp, parsear_clp

        super().__init__(padre)
        movimiento.aparecer_al_abrir(self)
        self.setWindowTitle("Pago en efectivo")
        self.setMinimumWidth(440)
        self._total = total_clp
        self._calcular = calcular_vuelto
        self._error_de_datos = DatosInvalidos
        self._revisar = VUELTO_PARA_REVISAR_CLP
        self._formatear = formatear_clp
        self._parsear = parsear_clp
        self.recibido: int | None = None

        from PySide6.QtWidgets import QFrame

        disposicion = QVBoxLayout(self)
        disposicion.setContentsMargins(28, 24, 28, 22)
        disposicion.setSpacing(6)

        # Arriba lo que se cobra; al medio lo que entrega el cliente; abajo, en su franja, lo
        # que se le devuelve. Cada cifra en su sitio y a su tamaño, sin frases en letra gigante.
        rotulo = QLabel("Total a pagar")
        rotulo.setObjectName("etiquetaTotalFuerte")
        disposicion.addWidget(rotulo)
        total = QLabel(formatear_clp(total_clp))
        total.setObjectName("valorTotal")
        disposicion.addWidget(total)
        disposicion.addSpacing(10)
        separador = QFrame()
        separador.setObjectName("separador")
        separador.setFixedHeight(1)
        disposicion.addWidget(separador)
        disposicion.addSpacing(12)

        disposicion.addWidget(QLabel("Paga con"))
        self.campo = QLineEdit("" if recibido_inicial is None else formatear_clp(recibido_inicial, False))
        self.campo.setObjectName("campoPago")
        self.campo.setMaxLength(14)
        self.campo.selectAll()
        self.campo.textChanged.connect(self._actualizar)
        disposicion.addWidget(self.campo)
        pista = QLabel("Si paga justo, deje el campo vacío y pulse Enter.")
        pista.setObjectName("subtitulo")
        pista.setWordWrap(True)
        disposicion.addWidget(pista)
        disposicion.addSpacing(12)

        franja = QFrame()
        franja.setObjectName("cajaVuelto")
        fila = QHBoxLayout(franja)
        fila.setContentsMargins(18, 12, 18, 12)
        self.rotulo_vuelto = QLabel("Vuelto")
        self.rotulo_vuelto.setObjectName("rotuloVuelto")
        fila.addWidget(self.rotulo_vuelto)
        fila.addStretch(1)
        self.vuelto = QLabel()
        self.vuelto.setObjectName("valorVuelto")
        fila.addWidget(self.vuelto)
        disposicion.addWidget(franja)
        disposicion.addSpacing(4)
        self.aviso = QLabel()
        self.aviso.setObjectName("mensajeError")
        self.aviso.setWordWrap(True)
        self.aviso.hide()  # su estilo lleva fondo: vacío se vería como un recuadro sin motivo
        disposicion.addWidget(self.aviso)
        disposicion.addSpacing(6)

        caja = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._cobrar = caja.button(QDialogButtonBox.StandardButton.Ok)
        self._cobrar.setText("Cobrar")
        self._cobrar.setObjectName("botonAccion")
        caja.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        caja.accepted.connect(self._confirmar)
        caja.rejected.connect(self.reject)
        disposicion.addWidget(caja)
        self.campo.setFocus()
        self._actualizar()

    def _leer(self) -> int | None:
        """El monto tecleado; None si el campo está vacío (pago justo).

        Raises:
            ValueError: si lo escrito no es un monto.
        """
        texto = self.campo.text().strip()
        return self._parsear(texto) if texto else None

    def _vuelto(self) -> tuple[int | None, str]:
        """El vuelto, o None y el motivo por el que no se puede cobrar todavía."""
        try:
            recibido = self._leer()
        except ValueError:
            return None, "Escriba el monto en pesos, por ejemplo 20.000."
        try:
            return self._calcular(self._total, recibido), ""
        except self._error_de_datos as error:
            return None, str(error)

    def _actualizar(self) -> None:
        vuelto, motivo = self._vuelto()
        self.aviso.hide()
        if vuelto is None:
            self.rotulo_vuelto.setText("Vuelto")
            self.vuelto.setText("—")
            self.aviso.setText(motivo)
            self.aviso.show()
            self._cobrar.setEnabled(False)
            return
        if not self.campo.text().strip():
            self.rotulo_vuelto.setText("Paga justo")
            self.vuelto.setText(self._formatear(0))
        else:
            self.rotulo_vuelto.setText("Vuelto")
            self.vuelto.setText(self._formatear(vuelto))
        if vuelto >= self._revisar:
            self.aviso.setText(f"Revise el monto: el vuelto es de {self._formatear(vuelto)}.")
            self.aviso.show()
        self._cobrar.setEnabled(True)

    def _confirmar(self) -> None:
        vuelto, _ = self._vuelto()
        if vuelto is None:
            return
        self.recibido = self._leer()
        self.accept()

    def pedir(self) -> tuple[bool, int | None]:
        """Abre el diálogo. Devuelve si se cobra y el monto recibido (None = pago justo)."""
        return bool(ejecutar_y_soltar(self)), self.recibido
