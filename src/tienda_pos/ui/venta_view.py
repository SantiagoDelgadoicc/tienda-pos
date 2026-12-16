"""Pantalla de venta: escanear, armar el carrito y cobrar.

Toda la pantalla está pensada para operarse sin ratón. El foco vuelve al campo de escaneo
después de cualquier acción, porque en una caja el cajero mira al cliente, no a la pantalla,
y si el foco se pierde el siguiente escaneo se pierde con él.
"""

from __future__ import annotations

import logging
import re
import uuid


from PySide6.QtCore import QEvent, QModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QKeyEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCompleter,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QSizePolicy,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..domain.errors import CajaCerrada, ErrorDominio, ProductoDeBaja, ProductoNoEncontrado
from ..domain.models import MedioPago, Producto, Usuario
from ..red.cliente import ServidorNoDisponible
from ..red.sesion import Sesion
from ..services import venta as servicio_venta
from ..services.preferencias import Preferencias
from ..services.venta import Carrito
from ..utils import sonido
from ..utils.money import formatear_clp, formatear_peso, precio_por_gramos
from ..utils.scanner import DetectorLector
from . import dialogos, estilos, iconos, movimiento, tablas
from ..utils.texto import sin_tildes
from .efectivo_view import pedir_apertura

_logger = logging.getLogger(__name__)

# Cuánto tiempo permanece visible un mensaje de éxito o de error antes de desvanecerse.
_MENSAJE_MS = 5000

#: Pausa de tecleo tras la que se busca por nombre. Lo bastante corta para que la lista salga
#: sin esperar, y lo bastante larga para no consultar la base con cada letra de "marraqueta".
_ESPERA_NOMBRE_MS = 180

#: Lo que se muestra de la búsqueda por nombre. El repositorio ya corta en 50.
_MAX_NOMBRES = 30

#: Cuánto se queda a la vista el aviso de una venta con vuelto: lo que dura contar el vuelto en
#: la mano. Eran 30 s; desde la fase 31 el aviso flota sobre la lista por peso y la tapaba medio
#: minuto ("se queda pegado", 2026-12-16): Santiago lo dejó en 5 s, como los demás. Además se
#: quita en cuanto el cajero escribe o escanea el siguiente producto (`_quitar_aviso_de_vuelto`).
_MENSAJE_VUELTO_MS = 5_000

#: Un código de barras al final de lo escrito en la búsqueda por nombre: alguien empezó a
#: escribir, se arrepintió y pasó el producto por la pistola sin volver al campo del código.
_CODIGO_AL_FINAL = re.compile(r"(\d{7,})$")

# Margen que se espera tras una ráfaga de lector antes de confirmar sin Enter. Suficiente
# para que llegue el Enter si el lector lo envía, e imperceptible si no lo hace.
_ESPERA_LECTOR_MS = 120

# Las columnas sin título son celdas de acción: copiar el código y ajustar la cantidad. Se
# resuelven con celdas normales y no con botones dentro de la tabla porque Qt deja vivos los
# widgets de las filas que desaparecen, y quedan flotando sobre la tabla.
_COLUMNAS = ("Código", "", "Producto", "Precio", "", "Cant.", "", "Desc.", "Subtotal")

COL_CODIGO = 0
COL_COPIAR = 1
COL_NOMBRE = 2
COL_PRECIO = 3
COL_MENOS = 4
COL_CANTIDAD = 5
COL_MAS = 6
COL_DESCUENTO = 7
COL_SUBTOTAL = 8

#: Los medios de pago, en el orden en que los recorre F11 y en que aparecen en pantalla.
#: Efectivo primero: es lo más frecuente y a lo que se vuelve tras cada venta.
MEDIOS = (MedioPago.EFECTIVO, MedioPago.DEBITO, MedioPago.CREDITO)
NOMBRE_MEDIO = {
    MedioPago.EFECTIVO: "Efectivo",
    MedioPago.DEBITO: "Débito",
    MedioPago.CREDITO: "Crédito",
}

#: Tamaños que puede tomar el total, de mayor a menor. Se usa el primero que quepa entero.
#: Medidos, no supuestos: a 62 px cabe un total de seis cifras —$480.000— en los 256 px útiles
#: de la tarjeta de cobro, y a 66 px ya no. Los de abajo son la red para una venta de siete
#: cifras, que se saldría a cualquier tamaño por encima de 52.
_TAMANOS_TOTAL = (62, 54, 48, 42)

#: Ancho útil dentro de la tarjeta de cobro: su ancho menos los dos márgenes laterales.
_ANCHO_TOTAL = 300 - 22 * 2

#: Proporción del interletrado respecto al tamaño. Cuanto más grande es la cifra, más se
#: aprieta, que es lo que pide la escala tipográfica de `docs/DESIGN.md`.
_INTERLETRADO_TOTAL = -0.035

#: Símbolos de las celdas de acción.
_COPIAR = "⧉"
_MENOS = "−"
_MAS = "+"


class _DelegadoDestello(QStyledItemDelegate):
    """Pinta la línea que acaba de cambiar con un lavado verde que se apaga.

    El carrito ya selecciona la línea tocada, pero la selección es un gris casi igual al
    papel y además se queda: no distingue «acaba de pasar» de «está ahí desde antes». El
    destello dura 700 ms, en el verde de «salió bien», y responde a lo que el cajero busca al
    oír el pitido: ¿cuál de todas se movió?

    Se pinta con un delegado y no cambiando el fondo de las celdas porque la selección de la
    hoja de estilos taparía cualquier fondo. Mientras dura el destello, la fila se dibuja
    como no seleccionada sobre el color mezclado; al terminar vuelve a su gris.
    """

    def __init__(self, vista: "VentaView") -> None:
        super().__init__(vista.tabla)
        self._vista = vista

    def paint(self, pintor, opcion, indice) -> None:  # noqa: D401 - lo nombra Qt
        intensidad = self._vista.intensidad_destello(indice.row())
        if intensidad <= 0:
            super().paint(pintor, opcion, indice)
            return

        paleta = estilos.actual
        seleccionada = bool(opcion.state & QStyle.StateFlag.State_Selected)
        base = QColor(paleta.seleccion if seleccionada else paleta.superficie)
        verde = QColor(paleta.exito_suave)
        mezcla = QColor(
            round(base.red() + (verde.red() - base.red()) * intensidad),
            round(base.green() + (verde.green() - base.green()) * intensidad),
            round(base.blue() + (verde.blue() - base.blue()) * intensidad),
        )
        pintor.fillRect(opcion.rect, mezcla)

        sin_seleccion = QStyleOptionViewItem(opcion)
        sin_seleccion.state &= ~QStyle.StateFlag.State_Selected
        super().paint(pintor, sin_seleccion, indice)


#: Datos de cada fila de la lista por peso.
_CODIGO = Qt.ItemDataRole.UserRole
_PRECIO = Qt.ItemDataRole.UserRole + 1


class _DelegadoPorPeso(QStyledItemDelegate):
    """Una fila de la lista por peso: el nombre a la izquierda y el precio del kilo a la derecha.

    El precio va en el gris del texto secundario: se lee si se busca, pero lo que se elige es el
    nombre. Un nombre largo se recorta con "…" antes de pisar el precio.
    """

    def sizeHint(self, opcion, indice):  # noqa: N802 - lo nombra Qt
        tamano = super().sizeHint(opcion, indice)
        tamano.setHeight(QFontMetrics(opcion.font).height() + 14)
        return tamano

    def paint(self, pintor, opcion, indice) -> None:
        precio = indice.data(_PRECIO) or ""
        metricas = QFontMetrics(opcion.font)
        ancho_precio = metricas.horizontalAdvance(precio) + 12
        nombre = indice.data(Qt.ItemDataRole.DisplayRole) or ""

        fondo = QStyleOptionViewItem(opcion)
        self.initStyleOption(fondo, indice)
        fondo.text = ""
        estilo = opcion.widget.style() if opcion.widget else QApplication.style()
        estilo.drawControl(QStyle.ControlElement.CE_ItemViewItem, fondo, pintor, opcion.widget)

        caja = opcion.rect.adjusted(10, 0, -10, 0)
        pintor.save()
        pintor.setFont(opcion.font)
        pintor.setPen(QColor(estilos.actual.texto))
        recortado = metricas.elidedText(
            nombre, Qt.TextElideMode.ElideRight, max(0, caja.width() - ancho_precio)
        )
        pintor.drawText(caja, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, recortado)
        pintor.setPen(QColor(estilos.actual.texto_suave))
        pintor.drawText(caja, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, precio)
        pintor.restore()


class VentaView(QWidget):
    """Pantalla principal del punto de venta."""

    #: Se emite cuando el usuario pide la pantalla de consulta de precio.
    consulta_solicitada = Signal()
    #: Se emite tras cerrar una venta, para que la ventana actualice sus indicadores.
    venta_registrada = Signal()

    def __init__(self, sesion: Sesion, padre: QWidget | None = None) -> None:
        super().__init__(padre)
        self._sesion = sesion
        #: Intento de cobro en curso. Ver `cobrar`.
        self._intento_cobro: str | None = None
        #: Con cuánto pagó el cliente en el último intento de cobro en efectivo que no llegó a
        #: registrarse. Si el cajero reintenta, la ventana del vuelto ya lo trae escrito.
        self._recibido_previo: int | None = None
        self._carrito = Carrito()
        self.usuario: Usuario | None = None
        self.preferencias = Preferencias()
        self._detector = DetectorLector()
        self._auto = QTimer(self)
        self._auto.setSingleShot(True)
        self._auto.timeout.connect(self._confirmar_automatico)
        # La búsqueda por nombre (fase 25): espera a que se deje de teclear, y lo elegido en la
        # lista se agrega en el siguiente giro del bucle y no dentro del evento de la lista, que
        # abriría la ventana del peso en medio de la tecla Enter (ver `_nombre_elegido`).
        self._detector_nombre = DetectorLector()
        self._espera_nombre = QTimer(self)
        self._espera_nombre.setSingleShot(True)
        self._espera_nombre.timeout.connect(self._buscar_nombres)
        self._auto_nombre = QTimer(self)
        self._auto_nombre.setSingleShot(True)
        self._auto_nombre.timeout.connect(self._codigo_en_el_campo_nombre)
        self._codigo_elegido: str | None = None
        self._agregar_elegido = QTimer(self)
        self._agregar_elegido.setSingleShot(True)
        self._agregar_elegido.timeout.connect(self._agregar_codigo_elegido)
        #: Último tamaño aplicado al total. Evita repintar la etiqueta en cada escaneo.
        self._tamano_total: int | None = None
        # Un único temporizador para el aviso, reutilizado en cada mensaje. Ver `_avisar`.
        self._temporizador_mensaje = QTimer(self)
        self._temporizador_mensaje.setSingleShot(True)
        #: Línea que destella y cuánto le queda, de 1 a 0. Ver `_DelegadoDestello`.
        self._fila_destello = -1
        self._intensidad_destello = 0.0
        self._anim_destello = movimiento.animacion(self, movimiento.DESTELLO_MS)
        # Se sostiene un instante en el verde lleno y después se apaga desacelerando: si
        # empezara a apagarse de inmediato, en una fila corta casi no se vería.
        self._anim_destello.setKeyValueAt(0.0, 1.0)
        self._anim_destello.setKeyValueAt(0.2, 1.0)
        self._anim_destello.setKeyValueAt(1.0, 0.0)
        self._anim_destello.valueChanged.connect(self._pintar_destello)

        self._construir()
        self.repintar()
        # El campo de escaneo se queda con el foco toda la sesión, así que es ahí donde hay
        # que interceptar las teclas que gobiernan el carrito.
        self.campo_codigo.installEventFilter(self)

    # ------------------------------------------------------------------ construcción

    def _construir(self) -> None:
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(24, 22, 24, 22)
        raiz.setSpacing(20)
        raiz.addWidget(self._panel_izquierdo(), stretch=1)
        raiz.addWidget(self._panel_totales(), stretch=0)

    def _panel_izquierdo(self) -> QWidget:
        contenedor = QWidget()
        contenedor.setObjectName("transparente")
        columna = QVBoxLayout(contenedor)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(14)

        columna.addWidget(self._campo_de_escaneo())
        columna.addWidget(self._tarjeta_carrito(), stretch=1)
        return contenedor

    def _campo_de_escaneo(self) -> QWidget:
        """El campo del código y, a su lado, el de buscar por nombre (fase 25).

        Van sueltos sobre el lienzo y no dentro de una tarjeta: son los únicos sitios donde el
        cajero escribe, y meterlos en una caja dentro de otra caja solo les quitaba peso. El
        del código se lleva más ancho porque es el de siempre, y el foco vuelve a él después
        de cada producto: la pistola escribe donde esté el foco.
        """
        fila = QWidget()
        fila.setObjectName("transparente")
        disposicion = QHBoxLayout(fila)
        disposicion.setContentsMargins(0, 0, 0, 0)
        disposicion.setSpacing(12)
        disposicion.addWidget(self._campo_codigo(), stretch=3)
        disposicion.addWidget(self._campo_nombre(), stretch=2)
        return fila

    def _campo_codigo(self) -> QLineEdit:
        """El campo grande, con el icono del lector dentro."""
        self.campo_codigo = QLineEdit()
        self.campo_codigo.setObjectName("campoEscaneo")
        self.campo_codigo.setPlaceholderText("Código de barras")
        self.campo_codigo.setClearButtonEnabled(True)
        self.campo_codigo.returnPressed.connect(self._procesar_codigo)
        self.campo_codigo.textEdited.connect(self._teclear)
        self.campo_codigo.textEdited.connect(self._quitar_aviso_de_vuelto)
        # Qt coloca la acción dentro del campo y desplaza el texto: es la forma de tener el
        # icono ahí dentro sin montar un contenedor con el campo sin borde.
        self._icono_campo = self.campo_codigo.addAction(
            iconos.icono("escanear", 24, estilos.actual.texto_apagado),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        return self.campo_codigo

    def _campo_nombre(self) -> QLineEdit:
        """Buscar por nombre sin abrir ventanas: se escribe "pan" y la lista sale debajo.

        Lo pidió el cliente el 2026-10-10: agregar el pan, que no trae código, exigía F3, una
        ventana para escribir y otra para elegir. Ahora es escribir, flechas y Enter. La lista
        llega con el primero marcado, así que si es ese basta con Enter.
        """
        self.campo_nombre = QLineEdit()
        self.campo_nombre.setObjectName("campoNombre")
        self.campo_nombre.setPlaceholderText("Por nombre (F3)")
        self.campo_nombre.setClearButtonEnabled(True)
        # Igual de alto que el del código, que lleva letra más grande.
        self.campo_nombre.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.campo_nombre.textEdited.connect(self._teclear_nombre)
        self.campo_nombre.textEdited.connect(self._quitar_aviso_de_vuelto)
        self.campo_nombre.returnPressed.connect(self._enter_en_nombre)
        self._icono_nombre = self.campo_nombre.addAction(
            iconos.icono("buscar", 20, estilos.actual.texto_apagado),
            QLineEdit.ActionPosition.LeadingPosition,
        )

        # El completador se monta a mano —`setWidget` y no `setCompleter`— para que no escriba
        # en el campo lo elegido ni filtre por su cuenta: la lista es la que dio la base.
        self._modelo_nombres = QStandardItemModel(self)
        self._completador = QCompleter(self._modelo_nombres, self)
        self._completador.setWidget(self.campo_nombre)
        self._completador.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._completador.setMaxVisibleItems(10)
        lista = QListView()
        lista.setObjectName("listaNombres")
        lista.setUniformItemSizes(True)
        self._completador.setPopup(lista)
        self._completador.activated[QModelIndex].connect(self._nombre_elegido)
        return self.campo_nombre

    def _tarjeta_carrito(self) -> QWidget:
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        estilos.aplicar_sombra(tarjeta)

        columna = QVBoxLayout(tarjeta)
        columna.setContentsMargins(20, 16, 20, 12)
        columna.setSpacing(0)

        cabecera = QHBoxLayout()
        cabecera.setContentsMargins(0, 0, 0, 0)
        titulo = QLabel("Carrito")
        titulo.setObjectName("tituloTarjeta")
        cabecera.addWidget(titulo)
        cabecera.addStretch()
        self.etiqueta_articulos = QLabel("Carrito vacío")
        self.etiqueta_articulos.setObjectName("ficha")
        cabecera.addWidget(self.etiqueta_articulos)
        columna.addLayout(cabecera)
        columna.addSpacing(14)

        # Carrito vacío y carrito con líneas son dos estados, no uno con la tabla a cero:
        # una cabecera de tabla sobre un vacío blanco no dice nada, y lo primero que ve un
        # cajero al abrir la caja es justamente esto.
        self._pila_carrito = QStackedWidget()
        self._pila_carrito.setObjectName("transparente")
        self._pila_carrito.addWidget(self._carrito_vacio())
        self._pila_carrito.addWidget(self._tabla_carrito())
        columna.addWidget(self._pila_carrito, stretch=1)
        return tarjeta

    def _carrito_vacio(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("transparente")
        columna = QVBoxLayout(panel)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(10)
        columna.addStretch()

        self._icono_vacio = QLabel()
        self._icono_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        columna.addWidget(self._icono_vacio)

        titulo = QLabel("Todavía no hay productos")
        titulo.setObjectName("consultaVacio")
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        columna.addWidget(titulo)

        pista = QLabel("Pase el primero por el lector para empezar la venta.")
        pista.setObjectName("subtitulo")
        pista.setAlignment(Qt.AlignmentFlag.AlignCenter)
        columna.addWidget(pista)

        columna.addStretch()
        return panel

    def _tabla_carrito(self) -> QTableWidget:
        self.tabla = QTableWidget(0, len(_COLUMNAS))
        # Sin marco propio: el marco ya lo pone la tarjeta que la contiene.
        self.tabla.setObjectName("tablaLimpia")
        self.tabla.setHorizontalHeaderLabels(_COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        # La tabla no se edita a mano: las cantidades se cambian con las acciones, para que
        # no exista forma de dejar una línea en un estado que el carrito no conozca.
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabla.setAlternatingRowColors(False)
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().setDefaultSectionSize(46)

        cabecera = self.tabla.horizontalHeader()
        cabecera.setHighlightSections(False)
        cabecera.setFixedHeight(34)
        # Solo el nombre del producto se estira; el resto ocupa lo que necesita, que en una
        # tabla de caja es lo que permite leerla de un vistazo.
        for columna in range(len(_COLUMNAS)):
            modo = (
                QHeaderView.ResizeMode.Stretch
                if columna == COL_NOMBRE
                else QHeaderView.ResizeMode.ResizeToContents
            )
            cabecera.setSectionResizeMode(columna, modo)

        tablas.alinear_cabeceras(
            self.tabla,
            (
                tablas.IZQUIERDA,   # código
                tablas.CENTRO,      # copiar
                tablas.IZQUIERDA,   # producto
                tablas.DERECHA,     # precio
                tablas.CENTRO,      # quitar una unidad
                tablas.CENTRO,      # cantidad
                tablas.CENTRO,      # agregar una unidad
                tablas.DERECHA,     # descuento
                tablas.DERECHA,     # subtotal
            ),
        )
        # Un clic en las celdas de acción ejecuta su acción; en cualquier otra, solo
        # selecciona la línea.
        self.tabla.cellClicked.connect(self._celda_pulsada)
        # La columna de descuentos solo aparece cuando hay alguno: una columna vacía en cada
        # venta normal sería ruido permanente por un caso ocasional.
        self.tabla.setColumnHidden(COL_DESCUENTO, True)
        # Guardado en la vista y no solo entregado a la tabla: si solo lo sujetara Qt, el
        # recolector de Python podría vaciarle el estado mientras la tabla lo sigue usando para
        # pintar cada fila (fase 23, lo mismo que congeló la caja con los diálogos).
        self._delegado_destello = _DelegadoDestello(self)
        self.tabla.setItemDelegate(self._delegado_destello)
        return self.tabla

    def _panel_totales(self) -> QWidget:
        """La columna derecha: lo que se está sumando arriba, lo que se cobra abajo.

        Son dos tarjetas y no una porque una sola, estirada a todo el alto, dejaba un hueco
        blanco enorme entre el título y las cifras. Partida en dos, ese hueco deja de ser un
        vacío y pasa a ser la separación entre dos cosas distintas: el detalle de la cuenta y
        el acto de cobrarla. El botón de cobrar sigue anclado abajo, que es donde la mano ya
        está y donde el cajero lo busca sin mirar.
        """
        panel = QWidget()
        panel.setObjectName("transparente")
        panel.setFixedWidth(300)

        columna = QVBoxLayout(panel)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(14)
        self.tarjeta_detalle = self._tarjeta_detalle()
        columna.addWidget(self.tarjeta_detalle)
        # Fase 31: los accesos por peso se quedan con el hueco. Si no hay productos por peso no
        # se muestran, y el hueco vuelve a ser del espaciador, como antes.
        self.tarjeta_peso = self._tarjeta_por_peso()
        columna.addWidget(self.tarjeta_peso, stretch=1)
        columna.addStretch(0)
        # El aviso flota sobre el final de la lista por peso, justo encima del cobro, sin ocupar
        # lugar en la columna (fase 31): con su propio lugar, a mitad de venta le quitaba a la
        # lista todo el hueco cada vez que se escaneaba algo. Ver `_ubicar_aviso`.
        self._aviso()
        self.mensaje.setParent(panel)
        # Deja pasar los clics: si tapa el buscador por peso, tocarlo tiene que llegar al buscador.
        self.mensaje.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._tarjeta_de_cobro = self._tarjeta_cobro()
        columna.addWidget(self._tarjeta_de_cobro)
        self._columna_derecha = panel
        panel.installEventFilter(self)
        return panel

    def _ubicar_aviso(self) -> None:
        """Pone el aviso a todo el ancho de la columna, pegado sobre la tarjeta de cobro."""
        ancho = self._columna_derecha.width()
        if self.mensaje.hasHeightForWidth():
            alto = self.mensaje.heightForWidth(ancho)
        else:
            alto = self.mensaje.sizeHint().height()
        arriba = self._tarjeta_de_cobro.geometry().top() - 14 - alto
        self.mensaje.setGeometry(0, max(0, arriba), ancho, alto)
        self.mensaje.raise_()

    def _aviso(self) -> QWidget:
        """El mensaje que confirma o rechaza cada escaneo.

        Desde la fase 31 flota sobre el final de la lista por peso, sin ocupar lugar en la
        columna (ver `_panel_totales`). Antes vivía en el hueco de esta columna y no bajo el
        campo de escaneo, que sería su sitio
        natural, por una razón práctica: ahí abajo empujaba el carrito hacia abajo al
        aparecer y lo subía al desvanecerse, de modo que la tabla daba un salto en cada
        producto. Aquí crece hacia arriba contra un espacio que ya estaba vacío, así que ni
        el carrito ni el botón de cobrar se mueven nunca. De paso queda al lado del total,
        que es lo otro que el cajero mira al terminar de pasar un producto.

        Se usa un mensaje en línea y no un diálogo porque interrumpir el flujo con una
        ventana modal por cada producto escaneado haría el sistema inusable.
        """
        self.mensaje = QLabel()
        # El id se fija ya en la construcción, y no solo al mostrar un aviso: Qt calcula el
        # relleno y el radio la primera vez que poliza el widget, y si entonces no hay
        # ninguna regla por id, el mensaje se queda para siempre pegado al borde. Las dos
        # variantes comparten geometría, así que alternarlas después solo cambia colores.
        self.mensaje.setObjectName("mensajeExito")
        self.mensaje.setWordWrap(True)
        self.mensaje.hide()
        # Entra con un fundido corto y se va con otro. Si llega un aviso con el anterior aún
        # a la vista, no vuelve a entrar: parpadea, que es lo que dice «esto es nuevo».
        self._fundido_mensaje = movimiento.Fundido(self.mensaje)
        self._temporizador_mensaje.timeout.connect(self._fundido_mensaje.ocultar)
        return self.mensaje

    def _tarjeta_detalle(self) -> QWidget:
        """Lo que se lleva sumado: subtotal y, si lo hay, el descuento.

        Con el carrito vacío no se muestra: una tarjeta que solo dice «SUBTOTAL $0» no
        informa de nada y deja la columna con un recuadro huérfano arriba. Aparece con el
        primer producto, que es cuando el número empieza a significar algo.
        """
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        estilos.aplicar_sombra(tarjeta)

        columna = QVBoxLayout(tarjeta)
        columna.setContentsMargins(22, 18, 22, 18)
        columna.setSpacing(0)

        self.valor_subtotal = QLabel("$0")
        self.valor_subtotal.setObjectName("valorSubtotal")
        columna.addLayout(self._renglon(self._etiqueta_pequena("Subtotal"), self.valor_subtotal))

        # Renglón del descuento: aparece solo cuando hay uno, para que una venta normal no
        # arrastre una línea a cero.
        self.fila_descuento = QWidget()
        self.fila_descuento.setObjectName("transparente")
        interior = QVBoxLayout(self.fila_descuento)
        interior.setContentsMargins(0, 12, 0, 0)
        interior.setSpacing(0)
        self.etiqueta_descuento = self._etiqueta_pequena("Descuento")
        # El rótulo dice de dónde sale el descuento y a veces no cabe en un renglón de 300 px.
        # Se parte en dos líneas antes que recortar la explicación, que es justo lo que evita
        # que un total más bajo de lo esperado parezca un error (D-012).
        self.etiqueta_descuento.setWordWrap(True)
        self.valor_descuento = QLabel("$0")
        self.valor_descuento.setObjectName("valorDescuento")
        interior.addLayout(self._renglon(self.etiqueta_descuento, self.valor_descuento))
        columna.addWidget(self.fila_descuento)
        self.fila_descuento.hide()

        # Recargo de los cigarros con tarjeta (fase 26, D-040): solo cuando lo hay, y diciendo
        # cuántas cajetillas y a cuánto, para que el cliente vea de dónde sale la diferencia.
        self.fila_recargo = QWidget()
        self.fila_recargo.setObjectName("transparente")
        interior = QVBoxLayout(self.fila_recargo)
        interior.setContentsMargins(0, 12, 0, 0)
        interior.setSpacing(0)
        self.etiqueta_recargo = self._etiqueta_pequena("Recargo cigarros")
        self.etiqueta_recargo.setWordWrap(True)
        self.valor_recargo = QLabel("$0")
        self.valor_recargo.setObjectName("valorDescuento")
        interior.addLayout(self._renglon(self.etiqueta_recargo, self.valor_recargo))
        columna.addWidget(self.fila_recargo)
        self.fila_recargo.hide()

        return tarjeta

    def _tarjeta_por_peso(self) -> QWidget:
        """Los productos por peso en lista, en el hueco de la columna derecha (fase 31).

        Lo pidió el cliente con una foto de ese hueco: buscar ahí solo entre lo que se vende
        por peso y verlo en lista. Un buscador y, debajo, la lista siempre a la vista, con los
        más vendidos del mes primero: el pan queda arriba sin buscarlo. Un clic o Enter abre la
        ventana del peso, igual que escanearlo.

        **Solo usa el espacio que sobra.** La tarjeta no reclama altura (política `Ignored` y
        sin mínimo): con la letra agrandada de la tienda, una primera versión con cuadrados
        aplastaba la tarjeta de cobro. Si el hueco se achica, la lista se acorta y se desplaza;
        si no cabe ni el buscador, la tarjeta se vacía (`_ajustar_por_peso`). Nada de lo que
        tiene se queda con el foco: el campo de escaneo sigue recibiendo la pistola.
        """
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        estilos.aplicar_sombra(tarjeta)
        tarjeta.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        columna = QVBoxLayout(tarjeta)
        # Sin esto, el layout le pondría a la tarjeta su propio mínimo y volvería a empujar.
        columna.setSizeConstraint(QVBoxLayout.SizeConstraint.SetNoConstraint)
        columna.setContentsMargins(14, 12, 14, 12)
        columna.setSpacing(8)

        self.campo_peso = QLineEdit()
        self.campo_peso.setObjectName("campoPorPeso")
        self.campo_peso.setPlaceholderText("Por peso")
        self.campo_peso.setClearButtonEnabled(True)
        self.campo_peso.textChanged.connect(self._filtrar_por_peso)
        self.campo_peso.returnPressed.connect(self._agregar_marcado_por_peso)
        self.campo_peso.installEventFilter(self)
        columna.addWidget(self.campo_peso)

        self.lista_peso = QListWidget()
        self.lista_peso.setObjectName("listaPorPeso")
        self.lista_peso.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.lista_peso.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista_peso.setUniformItemSizes(True)
        self.lista_peso.setItemDelegate(_DelegadoPorPeso(self.lista_peso))
        self.lista_peso.itemClicked.connect(
            lambda item: self._elegir_por_peso(item.data(_CODIGO))
        )
        self.lista_peso.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        columna.addWidget(self.lista_peso, stretch=1)

        self.sin_coincidencias_peso = QLabel("Ninguno coincide.")
        self.sin_coincidencias_peso.setObjectName("subtitulo")
        self.sin_coincidencias_peso.hide()
        columna.addWidget(self.sin_coincidencias_peso)

        #: Los productos por peso, en el orden en que se muestran.
        self._por_peso: list[Producto] = []
        tarjeta.installEventFilter(self)
        tarjeta.hide()
        return tarjeta

    def cargar_por_peso(self) -> None:
        """Pide los productos por peso. Se llama al mostrarse la pantalla de venta.

        Si la caja principal no contesta, queda la lista que había: la venta sigue pudiendo
        escanear, y el aviso de "sin conexión" ya lo da el cobro.
        """
        try:
            productos = self._sesion.productos_por_peso()
        except ErrorDominio as error:
            _logger.warning("No se pudieron cargar los productos por peso: %s", error)
            return
        self._por_peso = list(productos)
        self.tarjeta_peso.setVisible(bool(self._por_peso))
        self._filtrar_por_peso(self.campo_peso.text())

    @staticmethod
    def _sin_tildes(texto: str) -> str:
        return sin_tildes(texto)

    def _visibles_por_peso(self, texto: str) -> list[Producto]:
        """Los que tienen todas las palabras escritas, en cualquier orden y sin tildes."""
        palabras = self._sin_tildes(texto).split()
        return [
            producto
            for producto in self._por_peso
            if all(palabra in self._sin_tildes(producto.nombre) for palabra in palabras)
        ]

    def _retirar_aviso(self) -> None:
        """El aviso del último escaneo, fuera: el cajero ya está buscando por peso, y el aviso
        flota justo sobre el final de la lista (o sobre el buscador, con la letra grande)."""
        if self.mensaje.isVisible():
            self._temporizador_mensaje.stop()
            self._fundido_mensaje.ocultar()

    def _filtrar_por_peso(self, texto: str = "") -> None:
        if texto:
            self._retirar_aviso()
        self.lista_peso.clear()
        visibles = self._visibles_por_peso(texto)
        for producto in visibles:
            item = QListWidgetItem(producto.nombre)
            item.setData(_CODIGO, producto.codigo_barras)
            item.setData(_PRECIO, f"{formatear_clp(producto.precio_clp)}/kg")
            item.setToolTip(f"{producto.nombre} · {formatear_clp(producto.precio_clp)} el kilo")
            self.lista_peso.addItem(item)
        # Al escribir, el primero queda marcado: es el que agrega Enter.
        if visibles and texto.strip():
            self.lista_peso.setCurrentRow(0)
        self._sin_resultados_peso = bool(self._por_peso) and not visibles
        self._ajustar_por_peso()

    def _ajustar_por_peso(self) -> None:
        """Muestra lo que quepa en la altura que le tocó a la tarjeta, sin pedir más.

        La lista necesita al menos un renglón; el buscador, su propia altura. Lo que no cabe
        se oculta, en vez de dejar que el layout lo monte encima de otra cosa.
        """
        tarjeta = self.tarjeta_peso
        margenes = 24
        alto_campo = self.campo_peso.sizeHint().height()
        alto_fila = self.lista_peso.sizeHintForRow(0) if self.lista_peso.count() else 28
        libre = tarjeta.height() - margenes
        cabe_campo = libre >= alto_campo
        cabe_lista = libre - alto_campo - 8 >= alto_fila + 4
        self.campo_peso.setVisible(cabe_campo)
        sin_resultados = getattr(self, "_sin_resultados_peso", False)
        self.lista_peso.setVisible(cabe_lista and not sin_resultados)
        self.sin_coincidencias_peso.setVisible(cabe_lista and sin_resultados)

    def _agregar_marcado_por_peso(self) -> None:
        """Enter en el buscador: el marcado, o el primero si no hay ninguno marcado."""
        if not self.lista_peso.count():
            return
        item = self.lista_peso.currentItem() or self.lista_peso.item(0)
        self._elegir_por_peso(item.data(_CODIGO))

    def _elegir_por_peso(self, codigo: str) -> None:
        """Como escanearlo: pide el peso, lo agrega y devuelve el foco al escaneo."""
        self.campo_peso.blockSignals(True)
        self.campo_peso.clear()
        self.campo_peso.blockSignals(False)
        self._filtrar_por_peso("")
        self.agregar_por_codigo(codigo)

    def _tecla_en_buscador_peso(self, evento) -> bool:
        """Flechas para recorrer la lista sin soltar el buscador; Escape vuelve al escaneo."""
        if (
            evento.type() == QEvent.Type.ShortcutOverride
            and evento.key() == Qt.Key.Key_Escape
        ):
            # Mientras se busca por peso, Escape es "volver al escaneo", no el atajo de la ventana.
            evento.accept()
            return True
        if evento.type() == QEvent.Type.FocusIn:
            self._retirar_aviso()
        if evento.type() != QEvent.Type.KeyPress:
            return False
        if evento.key() == Qt.Key.Key_Escape:
            self.campo_peso.clear()
            self.enfocar_escaneo()
            return True
        if evento.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.lista_peso.count():
            paso = 1 if evento.key() == Qt.Key.Key_Down else -1
            fila = self.lista_peso.currentRow()
            fila = 0 if fila < 0 else max(0, min(self.lista_peso.count() - 1, fila + paso))
            self.lista_peso.setCurrentRow(fila)
            self.lista_peso.scrollToItem(self.lista_peso.item(fila))
            return True
        return False

    def showEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        super().showEvent(evento)
        # Al volver de Productos puede haber uno nuevo, y el orden sigue a lo vendido.
        self.cargar_por_peso()

    def _tarjeta_cobro(self) -> QWidget:
        """El total y las cuatro acciones que cierran o deshacen la venta."""
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjeta")
        estilos.aplicar_sombra(tarjeta)

        columna = QVBoxLayout(tarjeta)
        columna.setContentsMargins(22, 20, 22, 20)
        columna.setSpacing(0)

        etiqueta = self._etiqueta_pequena("Total a pagar")
        etiqueta.setObjectName("etiquetaTotalFuerte")
        columna.addWidget(etiqueta)
        columna.addSpacing(2)

        self.valor_total = QLabel("$0")
        self.valor_total.setObjectName("valorTotal")
        columna.addWidget(self.valor_total)
        columna.addSpacing(14)

        columna.addLayout(self._selector_de_pago())
        columna.addSpacing(12)

        self.boton_cobrar = QPushButton("Cobrar   ·   F12")
        self.boton_cobrar.setObjectName("botonPrincipal")
        self.boton_cobrar.setMinimumHeight(56)
        self.boton_cobrar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.boton_cobrar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.boton_cobrar.clicked.connect(self.cobrar)
        columna.addWidget(self.boton_cobrar)
        columna.addSpacing(10)

        # Las dos acciones intermedias van en una fila: bajan de peso frente a cobrar y
        # dejan sitio para que el total respire.
        pareja = QHBoxLayout()
        pareja.setContentsMargins(0, 0, 0, 0)
        pareja.setSpacing(8)
        self.boton_quitar = QPushButton("Quitar")
        self.boton_quitar.setToolTip("Quitar una unidad de la línea seleccionada   (F5)")
        self.boton_quitar.clicked.connect(self.quitar_linea_seleccionada)
        self.boton_descuento = QPushButton("Descuento")
        self.boton_descuento.setToolTip("Aplicar un descuento   (F4)")
        self.boton_descuento.clicked.connect(self.aplicar_descuento)
        for boton in (self.boton_quitar, self.boton_descuento):
            boton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            pareja.addWidget(boton)
        columna.addLayout(pareja)
        columna.addSpacing(8)

        self.boton_vaciar = QPushButton("Cancelar venta   ·   F6")
        self.boton_vaciar.setObjectName("botonPeligro")
        self.boton_vaciar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.boton_vaciar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.boton_vaciar.clicked.connect(self.cancelar_venta)
        columna.addWidget(self.boton_vaciar)

        return tarjeta

    def _selector_de_pago(self) -> QHBoxLayout:
        """Efectivo, débito o crédito, sobre el botón de cobrar (fase 17).

        Siempre a la vista y nunca dentro del diálogo de confirmación, porque ese diálogo se
        puede desactivar y el medio quedaría inalcanzable justo en la caja con más movimiento.
        Los botones no toman el foco: el campo de escaneo tiene que seguir recibiendo la
        pistola. Con el teclado, F11 los recorre.
        """
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        self._grupo_medios = QButtonGroup(self)
        self._grupo_medios.setExclusive(True)
        self._botones_medio: dict[MedioPago, QPushButton] = {}
        for medio in MEDIOS:
            boton = QPushButton(NOMBRE_MEDIO[medio])
            boton.setObjectName("segmentoPago")
            # El color del elegido lo pone la hoja de estilos según el medio (D-034).
            boton.setProperty("medio", str(medio))
            boton.setCheckable(True)
            boton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            boton.setToolTip("Con qué paga el cliente   (F11 cambia)")
            boton.clicked.connect(lambda _=False, m=medio: self._pulsar_medio(m))
            self._grupo_medios.addButton(boton)
            self._botones_medio[medio] = boton
            fila.addWidget(boton)
        self._medio = MedioPago.EFECTIVO
        self._botones_medio[self._medio].setChecked(True)
        return fila

    @property
    def medio_pago(self) -> MedioPago:
        """El medio con que se cobrará la venta en curso."""
        return self._medio

    def elegir_medio_pago(self, medio: MedioPago) -> None:
        self._medio = medio
        self._botones_medio[medio].setChecked(True)
        # Con tarjeta, el total puede cambiar por el recargo de los cigarros (fase 26): se lee el
        # vigente al marcarla, que es justo antes de decirle el total al cliente.
        if medio in servicio_venta.MEDIOS_CON_RECARGO and self._carrito.cajetillas:
            self._leer_recargo()
        if hasattr(self, "valor_total"):
            self._pintar_totales()

    def _leer_recargo(self) -> None:
        """Trae del servidor el recargo por cajetilla. Si no se puede, se queda el que había.

        Quedarse con el anterior no cobra de más ni de menos: el servidor compara el que se usó
        con el vigente y, si no es el mismo, no cobra y lo dice (`_recargo_de`).
        """
        try:
            self._carrito.recargo_unitario_clp = self._sesion.recargo_cigarro()
        except ErrorDominio:
            pass

    def recargo_cambiado(self) -> None:
        """El administrador cambió el recargo en esta caja: se relee y se repinta."""
        self._leer_recargo()
        self._pintar_totales()

    def alternar_medio_pago(self) -> None:
        """F11: efectivo, débito, crédito y vuelta a empezar. Dos pulsaciones como mucho."""
        siguiente = MEDIOS[(MEDIOS.index(self._medio) + 1) % len(MEDIOS)]
        self.elegir_medio_pago(siguiente)

    def _pulsar_medio(self, medio: MedioPago) -> None:
        self.elegir_medio_pago(medio)
        self.enfocar_escaneo()

    def _empezar_venta_nueva(self) -> None:
        """Deja la pantalla como para el próximo cliente.

        El medio vuelve a efectivo: un selector que se quedara en débito cobraría mal la
        primera venta de la mañana siguiente, que casi siempre es en efectivo.

        Y el intento de cobro se olvida. Si se quedara, el cobro del cliente siguiente viajaría
        con el identificador de un cobro anterior que quedó sin respuesta: el servidor lo
        tomaría por un reintento, devolvería la venta vieja y la nueva no se registraría.
        """
        self.elegir_medio_pago(MedioPago.EFECTIVO)
        self._intento_cobro = None
        self._recibido_previo = None
        # El recargo se vuelve a leer en la próxima venta con cigarros y tarjeta: el dueño pudo
        # cambiarlo desde la otra caja.
        self._carrito.recargo_unitario_clp = None

    @staticmethod
    def _renglon(etiqueta: QLabel, valor: QLabel) -> QHBoxLayout:
        """Rótulo a la izquierda, cifra a la derecha, como en un recibo.

        Apilados uno sobre otro ocupaban el doble de alto y obligaban a leer en zigzag; en un
        renglón, la vista baja por la columna de cifras y ya está.
        """
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(12)
        fila.addWidget(etiqueta, alignment=Qt.AlignmentFlag.AlignVCenter)
        fila.addStretch()
        valor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fila.addWidget(valor)
        return fila

    @staticmethod
    def _separador() -> QFrame:
        """Filete de 1 px. El alto se fija aquí: un QFrame sin forma no tiene tamaño propio
        y la hoja de estilos sola lo dejaría en nada."""
        linea = QFrame()
        linea.setObjectName("separador")
        linea.setFixedHeight(1)
        return linea

    @staticmethod
    def _etiqueta_pequena(texto: str) -> QLabel:
        """Etiqueta de un bloque de métrica: pequeña, gris y en mayúsculas.

        Las mayúsculas se ponen aquí y no en la hoja de estilos porque Qt no entiende
        `text-transform`.
        """
        etiqueta = QLabel(texto.upper())
        etiqueta.setObjectName("etiquetaTotal")
        return etiqueta

    # ------------------------------------------------------------------ acciones

    def repintar(self) -> None:
        """Vuelve a dibujar con los colores del tema actual lo que la hoja no alcanza.

        Son dos cosas: los colores de las celdas de acción, que se fijan al crearlas, y el
        icono del campo de escaneo, que es un mapa de píxeles ya pintado.
        """
        self._icono_campo.setIcon(
            iconos.icono("escanear", 24, estilos.actual.texto_apagado)
        )
        self._icono_nombre.setIcon(iconos.icono("buscar", 20, estilos.actual.texto_apagado))
        self._icono_vacio.setPixmap(
            iconos.pixmap("escanear", 44, estilos.actual.texto_apagado)
        )
        # El estilo del total lleva su propio color, así que hay que rehacerlo: si no, el
        # verde del tema anterior se quedaría puesto.
        self._tamano_total = None
        # Con la letra agrandada, el código de barras cede su columna al nombre del producto.
        # Medido a 1600 px de ancho: la tabla tiene 638 px útiles y, con letra normal, el
        # nombre ya solo se lleva 199; al agrandar crecen precio, cantidad y subtotal, y el
        # nombre quedaba en 137 px, con **todos** los productos cortados en "Bebida ...". El
        # código es lo que menos lee el cajero —ya lo escaneó— y sigue a mano en la ayuda del
        # botón de copiar y en la consulta de precio. La celda no se borra, solo se oculta:
        # las acciones de cada línea la usan para saber de qué producto se trata.
        self.tabla.setColumnHidden(COL_CODIGO, estilos.escala > 1.0)
        self._refrescar()

    def enfocar_escaneo(self) -> None:
        """Devuelve el foco al campo de escaneo y deja el campo listo para el siguiente.

        La búsqueda por nombre se vacía: es de un momento, y una palabra olvidada ahí haría
        que el próximo F3 abriera la lista de un producto de hace rato.
        """
        self._limpiar_nombre()
        self.campo_codigo.setFocus()
        self.campo_codigo.selectAll()

    def _teclear(self, texto: str) -> None:
        """Sigue la cadencia de escritura para reconocer una pistola sin Enter.

        Muchos lectores vienen configurados para enviar Enter al final, pero no todos. Si no
        lo hacen, el codigo se queda en el campo y parece que el lector no funciona. Al
        detectar una rafaga imposible para una persona, se confirma solo.
        """
        self._auto.stop()
        if not texto:
            self._detector.reiniciar()
            return

        self._detector.registrar()
        if self._detector.es_lector:
            self._auto.start(_ESPERA_LECTOR_MS)

    def _confirmar_automatico(self) -> None:
        if self.campo_codigo.text().strip():
            self._procesar_codigo()

    def _procesar_codigo(self) -> None:
        codigo = self.campo_codigo.text().strip()
        if not codigo:
            return
        self._auto.stop()
        self._detector.reiniciar()
        self.campo_codigo.clear()
        self.agregar_por_codigo(codigo)

    def agregar_por_codigo(self, codigo: str) -> None:
        """Busca el producto y lo añade al carrito, o explica por qué no se pudo."""
        try:
            producto = self._sesion.consultar_por_codigo(codigo)
        except ProductoDeBaja as error:
            # Fase 29: no es un código desconocido, es un producto que alguien dio de baja.
            dialogos.mostrar_error(
                self,
                f"{error}\n\nPara venderlo, actívelo en Productos: «Nuevo producto» con este "
                "mismo código.",
                "Producto dado de baja",
            )
            self.enfocar_escaneo()
            return
        except ProductoNoEncontrado:
            self._codigo_no_encontrado(codigo)
            return
        except ErrorDominio as error:
            self._avisar(str(error), exito=False)
            return

        gramos: int | None = None
        monto: int | None = None
        if producto.por_peso:
            # El pan, el pollo o el jamón (D-037): el código dice qué es, y el peso lo teclea
            # el cajero después de pesarlo, o el monto que pidió el cliente (fase 27).
            pesada = self.pedir_gramos(producto.nombre, producto.precio_clp)
            if pesada is None:
                self.enfocar_escaneo()
                return
            gramos, monto = pesada

        try:
            self._carrito.agregar(producto, gramos=gramos, monto_clp=monto)
        except ErrorDominio as error:
            self._avisar(str(error), exito=False)
            self.enfocar_escaneo()
            return

        self._refrescar()
        self._seleccionar(producto.codigo_barras)
        self._destellar(producto.codigo_barras)
        if gramos is None:
            aviso = f"{producto.nombre} · {formatear_clp(producto.precio_clp)}"
        else:
            if monto is None:
                monto = precio_por_gramos(producto.precio_clp, gramos)
            aviso = f"{producto.nombre} · {formatear_peso(gramos)} · {formatear_clp(monto)}"
        self._avisar(aviso, exito=True)
        self.enfocar_escaneo()

    def pedir_gramos(
        self,
        nombre: str,
        precio_kilo_clp: int,
        gramos_iniciales: int | None = None,
        monto_inicial: int | None = None,
    ) -> tuple[int, int | None] | None:
        """Pregunta el peso, o el monto pedido: devuelve (gramos, monto o None), o None si se
        canceló. Aparte para que las pruebas puedan contestar sin abrir la ventana."""
        return dialogos.DialogoPeso(
            nombre, precio_kilo_clp, self, gramos_iniciales, monto_inicial
        ).pedir()

    def cambiar_peso(self, codigo: str | None = None) -> None:
        """Vuelve a pesar una línea por peso: el cliente pidió un poco más, o se pesó mal."""
        codigo = codigo or self._codigo_seleccionado()
        if codigo is None:
            return
        linea = self._carrito.linea_de(codigo)
        if linea is None or not linea.por_peso:  # pragma: no cover - lo filtra quien llama
            return
        pesada = self.pedir_gramos(
            linea.nombre, linea.precio_unit_clp, linea.gramos, linea.monto_clp
        )
        if pesada is None:
            self.enfocar_escaneo()
            return
        gramos, monto = pesada
        try:
            self._carrito.cambiar_gramos(codigo, gramos, monto)
        except ErrorDominio as error:
            self._avisar(str(error), exito=False)
            self.enfocar_escaneo()
            return
        self._refrescar()
        self._seleccionar(codigo)
        self._destellar(codigo)
        self._avisar(f"{linea.nombre}: {formatear_peso(gramos)}.", exito=True)
        self.enfocar_escaneo()

    def _codigo_no_encontrado(self, codigo: str) -> None:
        dialogo = dialogos.DialogoCodigoNoEncontrado(codigo.strip(), self)
        dialogos.ejecutar_y_soltar(dialogo)
        if dialogo.buscar_por_nombre:
            self.buscar_por_nombre()
        else:
            self.enfocar_escaneo()

    def buscar_por_nombre(self) -> None:
        """F3, o "Buscar por nombre" en el aviso de código no encontrado: al campo del nombre."""
        self.campo_nombre.setFocus()
        self.campo_nombre.selectAll()

    def _limpiar_nombre(self) -> None:
        self._espera_nombre.stop()
        self._auto_nombre.stop()
        self._detector_nombre.reiniciar()
        self._completador.popup().hide()
        self.campo_nombre.clear()

    def _teclear_nombre(self, texto: str) -> None:
        """Programa la búsqueda, salvo que lo que llega sea una pistola."""
        self._espera_nombre.stop()
        self._auto_nombre.stop()
        if not texto.strip():
            self._detector_nombre.reiniciar()
            self._completador.popup().hide()
            return
        self._detector_nombre.registrar()
        if self._detector_nombre.es_lector:
            # Un lector sin Enter: como en el campo del código, se confirma solo.
            self._auto_nombre.start(_ESPERA_LECTOR_MS)
            return
        self._espera_nombre.start(_ESPERA_NOMBRE_MS)

    @staticmethod
    def _codigo_en_nombre(texto: str) -> str | None:
        """El código de barras que haya en lo escrito, si lo que se escribió es un código."""
        texto = texto.strip()
        if texto.isdigit():
            return texto
        coincidencia = _CODIGO_AL_FINAL.search(texto)
        return coincidencia.group(1) if coincidencia else None

    def _codigo_en_el_campo_nombre(self) -> None:
        codigo = self._codigo_en_nombre(self.campo_nombre.text())
        if codigo is not None:
            self._limpiar_nombre()
            self.agregar_por_codigo(codigo)

    def _consultar_nombres(self, texto: str):
        """Los productos que contienen `texto`, o None si no se pudo preguntar (y ya se avisó)."""
        try:
            return self._sesion.buscar_por_nombre(texto)[:_MAX_NOMBRES]
        except ErrorDominio as error:
            self._avisar(str(error), exito=False)
            return None

    def _buscar_nombres(self) -> None:
        """Rellena la lista con lo que hay escrito. Con menos de dos letras, sin lista."""
        texto = self.campo_nombre.text().strip()
        if len(texto) < 2 or self._codigo_en_nombre(texto) is not None:
            self._completador.popup().hide()
            return
        resultados = self._consultar_nombres(texto)
        if resultados is not None:
            self._mostrar_nombres(resultados)

    def _mostrar_nombres(self, resultados) -> None:
        self._modelo_nombres.clear()
        if not resultados:
            vacio = QStandardItem("No hay productos con ese nombre")
            vacio.setFlags(Qt.ItemFlag.NoItemFlags)
            self._modelo_nombres.appendRow(vacio)
        for producto in resultados:
            precio = formatear_clp(producto.precio_clp)
            if producto.por_peso:
                precio += " el kilo"
            fila = QStandardItem(f"{producto.nombre}   ·   {precio}")
            fila.setData(producto.codigo_barras, Qt.ItemDataRole.UserRole)
            fila.setEditable(False)
            self._modelo_nombres.appendRow(fila)

        # Al menos tan ancha como el campo, y más si los nombres lo piden: un nombre cortado en
        # "Pan amasa..." no deja distinguir el amasado del de molde.
        lista = self._completador.popup()
        ancho = max(
            self.campo_nombre.width(),
            min(560, lista.sizeHintForColumn(0) + 40) if resultados else 0,
        )
        rectangulo = self.campo_nombre.rect()
        rectangulo.setWidth(ancho)
        self._completador.complete(rectangulo)
        if resultados:
            lista.setCurrentIndex(self._completador.completionModel().index(0, 0))

    def _enter_en_nombre(self) -> None:
        """Enter en el campo del nombre, sin nada marcado en la lista.

        Si lo escrito es un código, se agrega como código. Si el nombre da un solo producto, se
        agrega. Si da varios, se abre la lista con el primero marcado.
        """
        # Qt entrega el mismo Enter a la lista y al campo. Si en la lista había algo marcado, el
        # Enter es de ella (`_nombre_elegido`): atenderlo aquí también agregaba el producto dos
        # veces cuando el nombre daba un solo resultado. Según el orden en que llegue, o la lista
        # sigue abierta o el campo ya está vacío; las dos cosas se miran.
        lista = self._completador.popup()
        if lista.isVisible() and lista.currentIndex().isValid():
            return
        texto = self.campo_nombre.text().strip()
        if not texto:
            return
        codigo = self._codigo_en_nombre(texto)
        if codigo is not None:
            self._limpiar_nombre()
            self.agregar_por_codigo(codigo)
            return
        self._espera_nombre.stop()
        if len(texto) < 2:
            self._avisar("Escriba al menos dos letras del nombre.", exito=False)
            return
        resultados = self._consultar_nombres(texto)
        if resultados is None:
            return
        if len(resultados) == 1:
            self._limpiar_nombre()
            self.agregar_por_codigo(resultados[0].codigo_barras)
            return
        self._mostrar_nombres(resultados)
        if not resultados:
            self._avisar("No se encontró ningún producto con ese nombre.", exito=False)

    def _nombre_elegido(self, indice: QModelIndex) -> None:
        """Enter o clic en la lista. Se agrega en el siguiente giro, fuera de este evento."""
        codigo = indice.data(Qt.ItemDataRole.UserRole)
        if not codigo:
            return
        self._codigo_elegido = codigo
        self._limpiar_nombre()
        self._agregar_elegido.start(0)

    def _agregar_codigo_elegido(self) -> None:
        codigo, self._codigo_elegido = self._codigo_elegido, None
        if codigo:
            self.agregar_por_codigo(codigo)

    # ------------------------------------------------------------------ teclado

    def eventFilter(self, objeto, evento) -> bool:  # noqa: N802 - lo nombra Qt
        """Convierte las teclas de dirección en acciones sobre el carrito.

        El cajero tiene una mano en el lector y la otra en el producto: obligarle a soltar
        algo para buscar el ratón es lo que hace lento un punto de venta. Las flechas y las
        teclas + y - solo se interceptan con el campo de escaneo vacío, que es su estado
        habitual; si hay un código a medio escribir, siguen sirviendo para editarlo.
        """
        if objeto is self.campo_codigo and evento.type() == QEvent.Type.KeyPress:
            if self._atajo_de_carrito(evento):
                return True
        if objeto is getattr(self, "campo_peso", None) and self._tecla_en_buscador_peso(evento):
            return True
        if objeto is getattr(self, "tarjeta_peso", None) and evento.type() == QEvent.Type.Resize:
            self._ajustar_por_peso()
        if objeto is getattr(self, "_columna_derecha", None) and evento.type() == QEvent.Type.Resize:
            # En el siguiente giro, cuando el layout ya movió la tarjeta de cobro.
            # Atado a la columna: si la pantalla se destruye antes, Qt lo cancela.
            QTimer.singleShot(0, objeto, self._ubicar_aviso)
        return super().eventFilter(objeto, evento)

    def _atajo_de_carrito(self, evento: QKeyEvent) -> bool:
        """Devuelve True si la tecla se consumió como acción del carrito."""
        tecla = evento.key()
        con_control = bool(evento.modifiers() & Qt.KeyboardModifier.ControlModifier)

        if con_control and tecla == Qt.Key.Key_C and not self.campo_codigo.hasSelectedText():
            self.copiar_codigo_seleccionado()
            return True

        # Arriba y abajo no hacen nada dentro de un campo de una sola línea, así que se
        # pueden tomar siempre.
        if tecla == Qt.Key.Key_Up:
            self.mover_seleccion(-1)
            return True
        if tecla == Qt.Key.Key_Down:
            self.mover_seleccion(1)
            return True

        # Con el carrito vacío las flechas no son un error del cajero, así que no se las
        # responde con un aviso: simplemente no hacen nada.
        if self.campo_codigo.text() or self._carrito.esta_vacio:
            return False

        if tecla in (Qt.Key.Key_Right, Qt.Key.Key_Plus):
            self.aumentar_cantidad()
            return True
        if tecla in (Qt.Key.Key_Left, Qt.Key.Key_Minus):
            self.disminuir_cantidad()
            return True
        return False

    def mover_seleccion(self, paso: int) -> None:
        """Mueve la línea seleccionada del carrito sin tocar el foco del campo."""
        filas = self.tabla.rowCount()
        if filas == 0:
            return
        actual = self.tabla.currentRow()
        # Sin nada seleccionado, abajo empieza por la primera y arriba por la última.
        destino = (0 if paso > 0 else filas - 1) if actual < 0 else actual + paso
        destino = max(0, min(filas - 1, destino))
        self.tabla.selectRow(destino)
        self.tabla.scrollToItem(self.tabla.item(destino, COL_CODIGO))

    # ------------------------------------------------------------------ cantidades

    def _codigo_seleccionado(self, aviso: bool = True) -> str | None:
        fila = self.tabla.currentRow()
        if fila < 0 or self.tabla.item(fila, COL_CODIGO) is None:
            if aviso:
                self._avisar("Seleccione primero una línea del carrito.", exito=False)
                self.enfocar_escaneo()
            return None
        return self.tabla.item(fila, COL_CODIGO).text()

    def aumentar_cantidad(self, codigo: str | None = None) -> None:
        """Suma una unidad a la línea indicada, o a la seleccionada."""
        codigo = codigo or self._codigo_seleccionado()
        if codigo is None:
            return
        linea = self._carrito.linea_de(codigo)
        if linea is None:  # pragma: no cover - la tabla siempre refleja el carrito
            return
        if linea.por_peso:
            # "Una más" no tiene sentido en 350 g de jamón: se vuelve a pesar.
            self.cambiar_peso(codigo)
            return

        try:
            self._carrito.cambiar_cantidad(codigo, linea.cantidad + 1)
        except ErrorDominio as error:
            self._avisar(str(error), exito=False)
            self.enfocar_escaneo()
            return

        self._refrescar()
        self._seleccionar(codigo)
        self._destellar(codigo)
        self._avisar(f"{linea.nombre}: {linea.cantidad} unidades.", exito=True)
        self.enfocar_escaneo()

    def disminuir_cantidad(self, codigo: str | None = None) -> None:
        """Quita una unidad. Al llegar a cero, la línea desaparece del carrito.

        Con varias unidades se quita una sola: es lo que ocurre cuando el cliente se
        arrepiente de uno de tres yogures, y es más frecuente que anular la línea entera.
        """
        codigo = codigo or self._codigo_seleccionado()
        if codigo is None:
            return
        linea = self._carrito.linea_de(codigo)
        if linea is None:  # pragma: no cover - la tabla siempre refleja el carrito
            return

        nombre = linea.nombre
        if linea.cantidad > 1 and not linea.por_peso:
            self._carrito.cambiar_cantidad(codigo, linea.cantidad - 1)
            self._avisar(f"Se quitó una unidad de {nombre}.", exito=True)
            self._refrescar()
            self._seleccionar(codigo)
        else:
            self._carrito.quitar(codigo)
            self._avisar(f"Se quitó {nombre} del carrito.", exito=True)
            self._refrescar()
        self.enfocar_escaneo()

    def copiar_codigo_seleccionado(self, codigo: str | None = None) -> None:
        """Deja el código de barras en el portapapeles.

        Sirve para pegarlo en el buscador del proveedor, en una planilla o en un mensaje al
        administrador, que es lo que se hace cuando un producto tiene el precio equivocado.
        """
        codigo = codigo or self._codigo_seleccionado()
        if codigo is None:
            return

        portapapeles = QGuiApplication.clipboard()
        if portapapeles is None:  # pragma: no cover - solo en entornos sin escritorio
            self._avisar("Este equipo no tiene portapapeles disponible.", exito=False)
            self.enfocar_escaneo()
            return

        portapapeles.setText(codigo)
        self._avisar(f"Código {codigo} copiado.", exito=True)
        self.enfocar_escaneo()

    def quitar_linea_seleccionada(self) -> None:
        """F5. Hace lo mismo que la flecha izquierda: quitar una unidad."""
        self.disminuir_cantidad()

    def aplicar_descuento(self) -> None:
        """Aplica, cambia o quita un descuento, sobre toda la venta o sobre un producto.

        El diálogo ofrece los dos ámbitos y llega con el de la venta marcado: es el caso
        frecuente, y el que ya conocía quien usaba la versión anterior.
        """
        if self._carrito.esta_vacio:
            self._avisar("Agregue productos antes de aplicar un descuento.", exito=False)
            self.enfocar_escaneo()
            return

        codigo = self._codigo_seleccionado(aviso=False)
        linea = self._carrito.linea_de(codigo) if codigo else None

        dialogo = dialogos.DialogoDescuento(
            self._carrito.base_descontable_clp, self, linea=linea
        )
        if not dialogo.exec():
            self.enfocar_escaneo()
            return

        try:
            if dialogo.ambito == dialogos.AMBITO_PRODUCTO and linea is not None:
                self._descuento_de_linea(dialogo, linea)
            else:
                self._descuento_de_venta(dialogo)
        except ErrorDominio as error:
            self._avisar(str(error), exito=False)

        self._refrescar()
        if codigo:
            self._seleccionar(codigo)
        self.enfocar_escaneo()

    def _descuento_de_venta(self, dialogo) -> None:
        if dialogo.quitar:
            self._carrito.quitar_descuento()
            self._avisar("Descuento de la venta retirado.", exito=True)
        elif dialogo.es_porcentaje:
            self._carrito.aplicar_descuento_porcentaje(dialogo.valor)
            self._avisar(f"Descuento del {dialogo.valor:g}% aplicado a la venta.", exito=True)
        else:
            self._carrito.aplicar_descuento_monto(int(dialogo.valor))
            self._avisar(
                f"Descuento de {formatear_clp(int(dialogo.valor))} aplicado a la venta.",
                exito=True,
            )

    def _descuento_de_linea(self, dialogo, linea) -> None:
        codigo = linea.codigo_barras
        if dialogo.quitar:
            self._carrito.quitar_descuento_linea(codigo)
            self._avisar(f"Descuento de {linea.nombre} retirado.", exito=True)
        elif dialogo.es_porcentaje:
            self._carrito.aplicar_descuento_linea_porcentaje(codigo, dialogo.valor)
            self._avisar(
                f"Descuento del {dialogo.valor:g}% aplicado a {linea.nombre}.", exito=True
            )
        else:
            self._carrito.aplicar_descuento_linea_monto(codigo, int(dialogo.valor))
            self._avisar(
                f"Descuento de {formatear_clp(int(dialogo.valor))} aplicado a "
                f"{linea.nombre}.",
                exito=True,
            )

    def cancelar_venta(self) -> None:
        if self._carrito.esta_vacio:
            self.enfocar_escaneo()
            return
        # Un cobro que se quedó sin respuesta pudo registrarse igual. Cancelar no lo deshace, y
        # quien cancela tiene que saberlo antes, no descubrirlo en el cierre.
        sin_respuesta = (
            "\n\nOjo: el último intento de cobro quedó sin respuesta de la caja principal y "
            "puede que se haya registrado. Revíselo en Ventas del día."
            if self._intento_cobro is not None
            else ""
        )
        if dialogos.confirmar(
            self,
            "Cancelar venta",
            f"Se quitarán los {self._carrito.cantidad_articulos} artículos del carrito.\n"
            f"¿Desea cancelar la venta?{sin_respuesta}",
            texto_si="Sí, cancelar",
        ):
            self._carrito.vaciar()
            self._empezar_venta_nueva()
            self._refrescar()
            self._avisar("Venta cancelada.", exito=True)
        self.enfocar_escaneo()

    def cobrar(self) -> None:
        """Cierra la venta previa confirmación."""
        # Red de seguridad: el arranque ya no deja entrar sin usuario, pero una venta sin
        # autor rompería el cierre por empleado que pidió el cliente, así que tampoco se cobra
        # sin uno. El servicio sigue aceptando `usuario=None` porque la regla "aquí siempre
        # hay sesión" es de la aplicación, no del negocio.
        if self.usuario is None:
            self._avisar("Inicie sesión antes de cobrar (F10).", exito=False)
            self.enfocar_escaneo()
            return
        if self._carrito.esta_vacio:
            self._avisar("No hay productos que cobrar.", exito=False)
            self.enfocar_escaneo()
            return

        total = formatear_clp(self._carrito.total_con(self._medio))
        recargo = self._carrito.recargo_clp(self._medio)
        recibido: int | None = None
        if self._medio is MedioPago.EFECTIVO and self._carrito.total_clp > 0:
            # En efectivo, la ventana del vuelto (fase 25, D-039). Ya es una confirmación, así
            # que reemplaza a la otra y aparece aunque la confirmación esté apagada en F9.
            # Lo que se cobra de verdad: redondeado a la decena (fase 30).
            cobrar, recibido = self.pedir_pago_efectivo(
                self._carrito.total_con(MedioPago.EFECTIVO), self._recibido_previo
            )
            if not cobrar:
                self.enfocar_escaneo()
                return
            self._recibido_previo = recibido
        # La confirmación se puede desactivar desde la configuración: en una caja con mucho
        # movimiento, un diálogo por venta son cientos de pulsaciones al día.
        elif self.preferencias.confirmar_cobro and not dialogos.confirmar(
            self,
            "Confirmar venta",
            f"Total a cobrar: {total}\n"
            + (f"Incluye recargo de cigarros: {formatear_clp(recargo)}\n" if recargo else "")
            + f"Pago: {NOMBRE_MEDIO[self._medio]}\n"
            f"{self._carrito.cantidad_articulos} artículos en {len(self._carrito.lineas)} "
            f"líneas.\n\n¿Confirma la venta?",
            texto_si="Sí, cobrar",
        ):
            self.enfocar_escaneo()
            return

        # Un identificador por intento de cobro, no por pulsación: si el primer intento
        # falla por la red y el cajero vuelve a pulsar, el servidor reconoce que es el mismo
        # cobro y devuelve la venta original en lugar de cobrar dos veces (D-024). Solo se
        # renueva cuando una venta se cierra de verdad.
        if self._intento_cobro is None:
            self._intento_cobro = str(uuid.uuid4())

        try:
            venta = self._cerrar_venta()
        except CajaCerrada:
            # Lo dice el servidor, no esta pantalla (D-036): con la caja cerrada no se cobra.
            # Se ofrece abrirla aquí mismo y, si se abre, se cobra sin volver a confirmar.
            if pedir_apertura(
                self._sesion, self.usuario, self, motivo="La caja está cerrada. Para cobrar hay que abrirla."
            ) is None:
                self._intento_cobro = None
                self.enfocar_escaneo()
                return
            try:
                venta = self._cerrar_venta()
            except ErrorDominio as error:
                self._cobro_fallido(error)
                return
        except ErrorDominio as error:
            self._cobro_fallido(error)
            return

        # Se compara antes de vaciar: en un reintento, la venta que devuelve el servidor es la del
        # primer intento, y el carrito pudo cambiar entre medio.
        es_lo_de_pantalla = self._es_el_carrito(venta)
        self._carrito.vaciar()
        self._empezar_venta_nueva()
        self._refrescar()
        # El medio del aviso es el de la venta que devolvió la base, no el que está marcado:
        # en un reintento el servidor devuelve la venta original, con el medio con que se
        # guardó, y es eso lo que el cajero tiene que ver.
        medio = f" · {NOMBRE_MEDIO[venta.medio_pago]}" if venta.medio_pago else ""
        vuelto = self._vuelto_de(venta, recibido)
        if vuelto:
            self._avisar(
                f"Venta N° {venta.folio} registrada por {formatear_clp(venta.total_clp)}{medio}."
                f"\nVuelto: {formatear_clp(vuelto)}",
                exito=True,
                duracion_ms=_MENSAJE_VUELTO_MS,
                de_vuelto=True,
            )
        else:
            self._avisar(
                f"Venta N° {venta.folio} registrada por {formatear_clp(venta.total_clp)}{medio}.",
                exito=True,
            )
        self.venta_registrada.emit()
        if not es_lo_de_pantalla:
            dialogos.mostrar_error(
                self,
                f"La venta N° {venta.folio} ya había quedado registrada en el intento anterior, "
                f"por {formatear_clp(venta.total_clp)}.\n\n"
                "El carrito cambió después, y esos cambios no están en la venta. Revise con el "
                "cliente: si falta cobrar algo, páselo como una venta nueva.",
                "Venta registrada en el intento anterior",
            )
        self.enfocar_escaneo()

    def pedir_pago_efectivo(
        self, total_clp: int, recibido_inicial: int | None = None
    ) -> tuple[bool, int | None]:
        """Con cuánto paga el cliente. Aparte para que las pruebas contesten sin abrir la ventana."""
        return dialogos.DialogoVuelto(total_clp, self, recibido_inicial).pedir()

    @staticmethod
    def _vuelto_de(venta, recibido: int | None) -> int | None:
        """El vuelto de la venta registrada, con su total y no con el del carrito.

        En un reintento el servidor devuelve la venta del primer intento, cuyo total puede no
        ser el que se tecleó; si el monto no alcanza para esa, no se inventa un vuelto.
        """
        if recibido is None or venta.medio_pago is not MedioPago.EFECTIVO:
            return None
        try:
            return servicio_venta.calcular_vuelto(venta.total_clp, recibido)
        except ErrorDominio:
            return None

    def _cobro_fallido(self, error: ErrorDominio) -> None:
        """Explica por qué no se cobró y decide si el próximo intento es el mismo cobro.

        Solo un cobro **sin respuesta** pudo haber quedado registrado, y solo entonces se conserva
        el intento para que reintentar no cobre dos veces (D-024). Cualquier otro error es el
        servidor contestando que no: la venta no existe, y el intento se olvida.
        """
        if not isinstance(error, ServidorNoDisponible):
            self._intento_cobro = None
            # Si fue porque el recargo de los cigarros cambió (fase 26), el total nuevo tiene que
            # estar ya en pantalla cuando el cajero lea el aviso y se lo diga al cliente.
            self._leer_recargo()
            self._pintar_totales()
        dialogos.mostrar_error(self, str(error))
        self.enfocar_escaneo()

    def _es_el_carrito(self, venta) -> bool:
        """Si la venta registrada es lo que está en pantalla: mismo total y mismas líneas."""

        def lineas(pares) -> list[tuple]:
            return sorted((l.codigo_barras, l.cantidad, l.gramos or 0) for l in pares)

        # Con el recargo de los cigarros, el total de una venta con tarjeta no es el del carrito
        # a secas (fase 26): se compara con el del medio con que se cobró.
        total = self._carrito.total_con(venta.medio_pago)
        return venta.total_clp == total and lineas(venta.lineas) == lineas(self._carrito.lineas)

    def _cerrar_venta(self):
        return self._sesion.cerrar_venta(
            self._carrito, self.usuario, self._intento_cobro, medio_pago=self._medio
        )

    # ------------------------------------------------------------------ presentación

    def _refrescar(self) -> None:
        """Vuelve a dibujar la tabla y los totales a partir del carrito."""
        # Un destello en curso apunta a un número de fila, que tras redibujar puede ser de
        # otro producto. Se corta; quien acaba de agregar algo lo vuelve a encender.
        self._anim_destello.stop()
        self._intensidad_destello = 0.0
        self._fila_destello = -1
        self.tabla.setRowCount(len(self._carrito.lineas))
        hay_descuento_de_linea = any(linea.tiene_descuento for linea in self._carrito.lineas)
        # La columna de descuentos solo aparece cuando hay alguno: una columna vacía en cada
        # venta normal sería ruido permanente por un caso ocasional.
        self.tabla.setColumnHidden(COL_DESCUENTO, not hay_descuento_de_linea)

        tope = servicio_venta.CANTIDAD_MAX_POR_LINEA
        for fila, linea in enumerate(self._carrito.lineas):
            # El código es referencia y no sigue al tamaño de letra: si creciera, le quitaría
            # ancho al nombre, que es lo que el cajero necesita leer.
            self._celda(fila, COL_CODIGO, linea.codigo_barras, fija=True)
            self._celda(fila, COL_NOMBRE, linea.nombre)
            if linea.gramos is not None:
                precio = f"{formatear_clp(linea.precio_unit_clp)}/kg"
                cantidad = formatear_peso(linea.gramos)
            else:
                precio = formatear_clp(linea.precio_unit_clp)
                cantidad = str(linea.cantidad)
            self._celda(fila, COL_PRECIO, precio, derecha=True)
            self._celda(fila, COL_CANTIDAD, cantidad, centrada=True, fuerte=True)
            self._celda(
                fila,
                COL_DESCUENTO,
                f"-{formatear_clp(linea.descuento_clp)}" if linea.tiene_descuento else "",
                derecha=True,
            )
            self._celda(
                fila, COL_SUBTOTAL, formatear_clp(linea.total_clp), derecha=True, fuerte=True
            )

            self._celda_accion(
                fila, COL_COPIAR, _COPIAR, f"Copiar el código {linea.codigo_barras}   (Ctrl+C)"
            )
            if linea.por_peso:
                self._celda_accion(
                    fila, COL_MENOS, _MENOS, f"Quitar {linea.nombre}   (flecha izquierda)"
                )
                self._celda_accion(
                    fila, COL_MAS, _MAS, f"Cambiar el peso de {linea.nombre}   (flecha derecha)"
                )
                continue
            self._celda_accion(
                fila,
                COL_MENOS,
                _MENOS,
                f"Quitar una unidad de {linea.nombre}   (flecha izquierda)",
            )
            self._celda_accion(
                fila,
                COL_MAS,
                _MAS,
                f"Agregar una unidad de {linea.nombre}   (flecha derecha)",
                activa=linea.cantidad < tope,
            )

        hay_algo = not self._carrito.esta_vacio
        self._pila_carrito.setCurrentIndex(0 if not hay_algo else 1)
        self.tarjeta_detalle.setVisible(hay_algo)
        self.etiqueta_articulos.setText(
            "Carrito vacío"
            if self._carrito.esta_vacio
            else f"{self._carrito.cantidad_articulos} artículos"
        )
        self._pintar_totales()

        hay_productos = not self._carrito.esta_vacio
        self.boton_cobrar.setEnabled(hay_productos)
        self.boton_quitar.setEnabled(hay_productos)
        self.boton_descuento.setEnabled(hay_productos)
        self.boton_vaciar.setEnabled(hay_productos)

    def _pintar_totales(self) -> None:
        """Subtotal, descuento, recargo y total. Aparte de la tabla: cambiar de medio no la toca."""
        carrito = self._carrito
        if (
            carrito.cajetillas
            and self._medio in servicio_venta.MEDIOS_CON_RECARGO
            and carrito.recargo_unitario_clp is None
        ):
            self._leer_recargo()
        self.valor_subtotal.setText(formatear_clp(carrito.subtotal_clp))
        self.valor_total.setText(formatear_clp(carrito.total_con(self._medio)))
        self._ajustar_total()

        descuento = carrito.descuento_clp
        self.fila_descuento.setVisible(descuento > 0)
        self.valor_descuento.setText(f"-{formatear_clp(descuento)}")
        # Cuando el descuento viene de varios sitios, el panel dice de dónde: si no, un
        # total más bajo de lo esperado no tendría explicación a la vista.
        hay_descuento_de_linea = any(linea.tiene_descuento for linea in carrito.lineas)
        self.etiqueta_descuento.setText(self._titulo_descuento(hay_descuento_de_linea).upper())

        recargo = carrito.recargo_clp(self._medio)
        # La misma fila sirve para el redondeo del efectivo (fase 30): nunca van juntos, porque
        # el recargo es solo con tarjeta y el redondeo solo en efectivo.
        redondeo = carrito.redondeo_clp(self._medio)
        self.fila_recargo.setVisible(recargo > 0 or redondeo != 0)
        if recargo:
            self.etiqueta_recargo.setText(
                f"RECARGO CIGARROS ({carrito.cajetillas} × "
                f"{formatear_clp(carrito.recargo_unitario_clp or 0)})"
            )
            self.valor_recargo.setText(f"+{formatear_clp(recargo)}")
        elif redondeo:
            self.etiqueta_recargo.setText("REDONDEO")
            signo = "+" if redondeo > 0 else "-"
            self.valor_recargo.setText(f"{signo}{formatear_clp(abs(redondeo))}")

    def _ajustar_total(self) -> None:
        """Pinta el total al mayor tamaño que quepa dentro de la tarjeta.

        Es la cifra que el cajero lee de lejos y la que el cliente busca en la pantalla, así
        que se le da todo el tamaño que admite la tarjeta. El tope son 62 px, que es lo que
        aguanta un total de seis cifras; una venta de siete baja un escalón en lugar de
        salirse del borde, que es justo lo que no puede pasar delante de un cliente.

        El tamaño se aplica sobre la etiqueta y no desde la hoja de estilos porque depende
        del texto, no del tema. Solo se repinta cuando cambia de escalón: una venta corriente
        no lo toca en ningún escaneo.

        Tampoco sigue al ajuste de tamaño de letra de la configuración: ya es el mayor que
        cabe en la tarjeta, y agrandarlo más solo haría que un total de seis cifras se saliera
        del borde.
        """
        texto = self.valor_total.text()
        # La fuente de medir se arma entera aquí, con el peso y el interletrado que se van a
        # aplicar. Partir de la que tenga puesta la etiqueta haría que la medida dependiera
        # del tamaño anterior, y la elección saldría distinta según el orden de los totales.
        fuente = QFont(self.valor_total.font())
        fuente.setWeight(QFont.Weight.Bold)

        elegido = _TAMANOS_TOTAL[-1]
        for tamano in _TAMANOS_TOTAL:
            fuente.setPixelSize(tamano)
            fuente.setLetterSpacing(
                QFont.SpacingType.AbsoluteSpacing, tamano * _INTERLETRADO_TOTAL
            )
            if QFontMetrics(fuente).horizontalAdvance(texto) <= _ANCHO_TOTAL:
                elegido = tamano
                break

        if elegido == self._tamano_total:
            return
        self._tamano_total = elegido
        self.valor_total.setStyleSheet(
            f"font-size: {elegido}px;"
            f" font-weight: 700;"
            f" letter-spacing: {elegido * _INTERLETRADO_TOTAL:.2f}px;"
            f" color: {estilos.actual.exito};"
        )

    def _titulo_descuento(self, hay_descuento_de_linea: bool) -> str:
        if not hay_descuento_de_linea:
            return "Descuento"
        if self._carrito.descuento_venta_clp > 0:
            return "Descuento (venta y productos)"
        return "Descuento en productos"

    def _celda_accion(self, fila: int, columna: int, simbolo: str, ayuda: str, activa: bool = True) -> None:
        """Celda que se comporta como un botón: un símbolo centrado sobre un fondo suave.

        Se usa una celda y no un QPushButton porque los widgets incrustados en una tabla que
        se redibuja entera en cada escaneo dejan restos visibles, y en una caja eso se
        traduce en botones que no hacen nada donde ya no hay producto.
        """
        from PySide6.QtGui import QBrush, QColor

        from . import estilos

        celda = QTableWidgetItem(simbolo if activa else "")
        celda.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        celda.setToolTip(ayuda if activa else "")
        if activa:
            paleta = estilos.actual
            celda.setBackground(QBrush(QColor(paleta.superficie_alterna)))
            celda.setForeground(QBrush(QColor(paleta.texto_suave)))
            fuente = celda.font()
            fuente.setBold(True)
            # Son botones, no datos: no siguen al tamaño de letra (ver `estilos.ESCALA_TEXTO`).
            fuente.setPixelSize(estilos.LETRA_BASE)
            celda.setFont(fuente)
        self.tabla.setItem(fila, columna, celda)

    def _celda_pulsada(self, fila: int, columna: int) -> None:
        """Ejecuta la acción de la celda pulsada, si es una de las de acción."""
        item = self.tabla.item(fila, COL_CODIGO)
        if item is None:  # pragma: no cover - la tabla siempre refleja el carrito
            return
        codigo = item.text()

        if columna == COL_COPIAR:
            self.copiar_codigo_seleccionado(codigo)
        elif columna == COL_MENOS:
            self.disminuir_cantidad(codigo)
        elif columna == COL_MAS:
            self.aumentar_cantidad(codigo)

    def _celda(
        self,
        fila: int,
        columna: int,
        texto: str,
        derecha: bool = False,
        centrada: bool = False,
        fuerte: bool = False,
        fija: bool = False,
    ) -> None:
        celda = QTableWidgetItem(texto)
        if derecha:
            celda.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        elif centrada:
            celda.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if fuerte or fija:
            fuente = celda.font()
            if fuerte:
                fuente.setBold(True)
            if fija:
                fuente.setPixelSize(estilos.LETRA_BASE)
            celda.setFont(fuente)
        self.tabla.setItem(fila, columna, celda)

    def _seleccionar(self, codigo_barras: str) -> None:
        for fila in range(self.tabla.rowCount()):
            if self.tabla.item(fila, COL_CODIGO).text() == codigo_barras:
                self.tabla.selectRow(fila)
                self.tabla.scrollToItem(self.tabla.item(fila, COL_CODIGO))
                return

    def _destellar(self, codigo_barras: str) -> None:
        """Hace destellar la línea de ese producto. Solo al agregar o sumar unidades: quitar
        no destella, porque el verde dice «entró» y ahí no entró nada."""
        if not movimiento.activo():
            return
        self._pintar_destello(0.0)
        for fila in range(self.tabla.rowCount()):
            item = self.tabla.item(fila, COL_CODIGO)
            if item is not None and item.text() == codigo_barras:
                self._fila_destello = fila
                self._anim_destello.stop()
                self._anim_destello.start()
                # La animación da su primer valor en el siguiente fotograma; el verde tiene
                # que estar ya en el repintado que sigue al escaneo, no 16 ms después.
                self._pintar_destello(1.0)
                return

    def intensidad_destello(self, fila: int) -> float:
        """Cuánto verde lleva la fila, de 0 a 1. Lo consulta el delegado al pintar."""
        return self._intensidad_destello if fila == self._fila_destello else 0.0

    def _pintar_destello(self, valor) -> None:
        self._intensidad_destello = float(valor)
        if self._intensidad_destello <= 0:
            fila, self._fila_destello = self._fila_destello, -1
        else:
            fila = self._fila_destello
        if 0 <= fila < self.tabla.rowCount():
            # Solo se repinta la franja de esa fila, no la tabla entera: el destello corre
            # a la vez que el siguiente escaneo, y ahí cada milisegundo cuenta (D-022).
            modelo = self.tabla.model()
            rect = self.tabla.visualRect(modelo.index(fila, 0))
            rect.setLeft(0)
            rect.setRight(self.tabla.viewport().width())
            self.tabla.viewport().update(rect)

    def _quitar_aviso_de_vuelto(self, *_args) -> None:
        """El vuelto ya se contó: el cajero empezó con el siguiente cliente."""
        if getattr(self, "_aviso_de_vuelto", False):
            self._aviso_de_vuelto = False
            self._retirar_aviso()

    def _avisar(
        self, texto: str, exito: bool, duracion_ms: int = _MENSAJE_MS, de_vuelto: bool = False
    ) -> None:
        """Muestra un mensaje breve en la columna de totales. Ver `_aviso`."""
        self._aviso_de_vuelto = de_vuelto
        sonido.exito() if exito else sonido.error()
        self.mensaje.setText(texto)
        self.mensaje.setObjectName("mensajeExito" if exito else "mensajeError")
        # Qt no reevalúa la hoja de estilos al cambiar el objectName; hay que forzarlo.
        self.mensaje.style().unpolish(self.mensaje)
        self.mensaje.style().polish(self.mensaje)
        self._ubicar_aviso()
        self._fundido_mensaje.mostrar()
        # La cuenta atrás se reinicia, no se acumula. Antes cada aviso programaba un
        # temporizador nuevo sin cancelar el anterior, así que escanear un producto a los
        # 4,8 s del anterior hacía que el temporizador viejo escondiera el mensaje nuevo a
        # los 200 ms. Parecía un fallo de pintado y era un temporizador de más.
        self._temporizador_mensaje.start(duracion_ms)

    # ------------------------------------------------------------------ consultas

    @property
    def carrito(self) -> Carrito:
        return self._carrito
