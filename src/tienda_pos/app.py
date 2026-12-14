"""Arranque de la aplicación.

Orden de inicio, y el motivo de cada paso:

1. Registro de sucesos, para que cualquier fallo posterior quede documentado.
2. Manejador global de errores, para que nada cierre la aplicación por sorpresa.
3. Respaldo de la base de datos, antes de tocarla.
4. Apertura y migración de la base.
5. Acceso con PIN.
6. Ventana principal.
"""

from __future__ import annotations

import logging
import sqlite3
import sys
import time

from PySide6.QtWidgets import QApplication, QMessageBox

from . import config
from .db.inicio import abrir_base_datos
from .db.respaldo import cerrar_limpiamente, crear_respaldo
from .domain.errors import ErrorDominio
from .red import config_red, diagnostico
from .red.cliente import ServidorNoDisponible, SesionRemota, VersionIncompatible
from .red.config_red import Modo
from .red.sesion import Sesion, SesionLocal
from .red.servidor import ServidorTienda
from .services import auth
from .ui import errores, estilos
from .ui.main_window import VentanaPrincipal

_logger = logging.getLogger(__name__)

# Centinela para "se cerró el acceso": se sale sin ruido, sin ventana huérfana.
_CANCELADO = object()


def _crear_aplicacion() -> QApplication:
    """Crea la QApplication ya vestida con las preferencias guardadas.

    El tema se aplica aquí y no en la ventana principal porque el diálogo de acceso aparece
    antes que ella: si no, el PIN se pediría siempre sobre fondo claro y la aplicación
    cambiaría de color a mitad del arranque.
    """
    from .services import preferencias as servicio_preferencias
    from .utils import sonido

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(config.NOMBRE_COMERCIAL)
    app.setApplicationVersion(config.VERSION)
    app.setOrganizationName(config.NOMBRE_APP)

    preferidas = servicio_preferencias.cargar()
    estilos.aplicar(app, preferidas.tema, preferidas.tamano_texto)
    sonido.habilitado = preferidas.sonido
    return app


def _iniciar_sesion(sesion: Sesion, conexion: sqlite3.Connection | None = None):
    """Pide el PIN al arrancar. **Nunca deja entrar sin usuario.**

    Antes, una base sin usuarios dejaba entrar sin sesión y las ventas quedaban sin autor. El
    cliente pidió saber qué empleado vendió qué, y eso no se puede con ventas anónimas. Ahora:

    - **Base sin ningún usuario, en este PC** (modo suelto o servidor): se crea el primer
      administrador, se enseña su PIN y se pide el acceso como a cualquiera. Pedirlo, en vez
      de entrar directamente, confirma que el PIN quedó anotado.
    - **Usuarios pero ninguno activo**: no hay forma segura de entrar desde aquí; se explica
      cómo rescatar al administrador.
    - **Caja secundaria y la principal sin usuarios**: se explica que se creen allí. Crearlos
      por la red sería dejar la puerta abierta a cualquiera del mismo cable.

    `conexion` solo llega en los modos que tienen base propia.
    """
    from .ui.login_dialog import DialogoLogin

    if not sesion.listar_usuarios():
        if conexion is not None and not auth.hay_usuarios(conexion):
            if not _crear_primer_administrador(conexion):
                return _CANCELADO
        else:
            _explicar_sin_usuarios(es_caja_secundaria=conexion is None)
            return _CANCELADO

    usuario = DialogoLogin.pedir(sesion)
    if usuario is None:
        return _CANCELADO

    _logger.info("Sesión iniciada: %s (%s)", usuario.nombre, usuario.rol)
    return usuario


def _crear_primer_administrador(conexion: sqlite3.Connection) -> bool:
    """Crea el administrador de una instalación nueva y enseña su PIN. False si se canceló."""
    from .ui.usuarios_view import DialogoPin, DialogoPrimerAdministrador

    dialogo = DialogoPrimerAdministrador()
    while dialogo.exec():
        try:
            usuario, pin = auth.crear_primer_administrador(conexion, dialogo.nombre)
        except ErrorDominio as error:
            dialogo.fallar(str(error))
            continue
        DialogoPin.mostrar("Primer administrador", usuario, pin)
        return True
    return False


def _explicar_sin_usuarios(es_caja_secundaria: bool) -> None:
    if es_caja_secundaria:
        _logger.warning("La caja principal no tiene usuarios activos")
        QMessageBox.critical(
            None,
            "No hay usuarios",
            "La caja principal no tiene ningún usuario activo.\n\n"
            "Ábrala y cree allí los usuarios: esta caja los verá en cuanto existan.",
        )
    else:
        _logger.warning("No hay usuarios activos en la base")
        QMessageBox.critical(
            None,
            "No hay usuarios activos",
            "Todos los usuarios de esta caja están dados de baja.\n\n"
            "Para recuperar el acceso, ejecute el programa con la opción "
            "--reiniciar-admin (ver la documentación técnica).",
        )


def verificar() -> int:
    """Comprobación de arranque, sin interfaz visible ni intervención de nadie.

    Existe para poder responder con hechos a la pregunta "¿esto funciona en el computador
    del cliente?" antes de la demostración: arranca todo el sistema, crea la base, monta la
    ventana y mide cuánto tarda. Devuelve 0 si todo fue bien.

    El resultado se escribe en un archivo además de devolverse como código de salida, porque
    el ejecutable se construye sin consola y no habría dónde leerlo.
    """
    import time

    from .utils.logging_setup import configurar

    inicio = time.perf_counter()
    informe = config.directorio_datos() / "autocomprobacion.txt"
    lineas: list[str] = []

    try:
        config.asegurar_directorios()
        configurar()
        app = _crear_aplicacion()

        # Sin datos de ejemplo: esta comprobación se ejecuta en el PC de la tienda, y sembrar
        # ahí el catálogo de muestra es como acabaron mezclados los 65 productos de ejemplo con
        # el catálogo real. Una base vacía y migrada no molesta: el primer arranque de verdad
        # pedirá crear al administrador.
        # Respaldo antes de abrir, como al arrancar de verdad: abrir puede migrar la base.
        crear_respaldo()
        conexion = abrir_base_datos(con_datos_demo=False)
        from .repositories import productos as repo_productos

        lineas.append(f"Productos en el catálogo: {repo_productos.contar(conexion)}")

        ventana = VentanaPrincipal(SesionLocal(conexion))
        ventana.mostrar_venta()
        app.processEvents()
        ventana.close()
        conexion.close()

        transcurrido = time.perf_counter() - inicio
        lineas.append(f"Arranque completo en {transcurrido:.2f} s")
        lineas.append("RESULTADO: CORRECTO")
        codigo = 0
    except Exception as error:  # noqa: BLE001 - es una comprobación: interesa cualquier fallo
        _logger.exception("La autocomprobación falló")
        lineas.append(f"RESULTADO: FALLO · {error!r}")
        codigo = 1

    informe.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return codigo


def reiniciar_admin() -> int:
    """`PuntoYFamaCaja.exe --reiniciar-admin`: recupera un administrador si nadie recuerda el PIN.

    Sin esto, olvidar el único PIN de administrador dejaría la tienda sin poder crear
    usuarios, cambiar precios ni ver el cierre, y sin forma de arreglarlo desde el programa. Pasa
    más fácil que antes, justo porque ya no hay PIN publicados en el manual.

    Funciona con **diálogos y no por consola**: el ejecutable se construye sin consola, así que
    no habría dónde escribir el nombre ni dónde leer el PIN. Y **solo en el PC que guarda la
    base**: en la caja secundaria no hay base que tocar, y hacerlo por la red está excluido a
    propósito. Deja constancia en el registro (`auth.rescatar_administrador`) y hace un respaldo
    antes de tocar nada. Con el programa abierto se niega (fase 28).
    """
    from .utils.logging_setup import configurar

    config.asegurar_directorios()
    configurar()
    _crear_aplicacion()
    titulo = "Rescate de administrador"

    if config_red.cargar().modo is Modo.CAJA:
        QMessageBox.warning(
            None,
            titulo,
            "Este equipo es la caja secundaria y no guarda la base de datos.\n\n"
            "Ejecute --reiniciar-admin en la caja principal.",
        )
        return 1

    # Con el programa abierto no: cambiaría la base por debajo de una caja que está vendiendo.
    candado = tomar_candado()
    if candado is None:
        QMessageBox.warning(
            None,
            titulo,
            f"{config.NOMBRE_COMERCIAL} está abierto en este equipo. Ciérrelo y vuelva a "
            "intentarlo.",
        )
        return 1
    try:
        return _rescatar(titulo)
    finally:
        candado.unlock()


def _rescatar(titulo: str) -> int:
    from PySide6.QtWidgets import QInputDialog

    from .ui.usuarios_view import DialogoPin

    nombre, aceptado = QInputDialog.getText(
        None,
        titulo,
        "Nombre del administrador que hay que recuperar.\n\n"
        "Si ya existe, recibirá un PIN nuevo. Si no existe, se creará.",
        text="Administrador",
    )
    if not aceptado:
        return 0

    crear_respaldo()
    try:
        conexion = abrir_base_datos(con_datos_demo=False)
    except Exception as error:  # noqa: BLE001 - sin base no hay rescate posible
        _logger.exception("Rescate de administrador: no se pudo abrir la base")
        QMessageBox.critical(None, titulo, f"No fue posible abrir la base de datos.\n\n{error}")
        return 1

    try:
        usuario, pin = auth.rescatar_administrador(conexion, nombre)
    except ErrorDominio as error:
        QMessageBox.warning(None, titulo, str(error))
        return 1
    finally:
        conexion.close()

    DialogoPin.mostrar("Administrador recuperado", usuario, pin)
    return 0


#: Archivo que marca que el programa está abierto en este equipo (fase 28).
ARCHIVO_CANDADO = "programa.lock"


def tomar_candado():  # -> QLockFile | None
    """Marca que el programa está abierto en este equipo. None si ya lo estaba.

    Lo que pasó el 2026-10-21 (y antes el 2026-09-26): en el PC 1 quedaron dos programas
    abiertos; el segundo no pudo abrir el puerto, vendía, pero no atendía a la caja 2, y nadie
    se daba cuenta de cuál era cuál. Con esto el segundo ni siquiera arranca.

    `QLockFile` reconoce un candado abandonado por un programa que se cerró de golpe (mira si
    su proceso sigue vivo), así que un corte de luz no deja el programa sin poder abrirse. Sin
    caducidad por tiempo: un programa abierto toda la semana sigue siendo el dueño.
    """
    from PySide6.QtCore import QLockFile

    candado = QLockFile(str(config.directorio_datos() / ARCHIVO_CANDADO))
    candado.setStaleLockTime(0)
    if candado.tryLock(0):
        return candado
    _logger.warning("El programa ya está abierto en este equipo: no se abre otra vez")
    return None


def _avisar_ya_abierto() -> None:
    QMessageBox.information(
        None,
        f"{config.NOMBRE_COMERCIAL} ya está abierto",
        f"{config.NOMBRE_COMERCIAL} ya está abierto en este equipo.\n\n"
        "Use la ventana que ya está abierta: puede estar minimizada o detrás de otra. "
        "Mire la barra de tareas, abajo.\n\n"
        "Si no aparece en ningún lado o no responde, reinicie el equipo.",
    )


def ejecutar(demo: bool = False) -> int:
    """Punto de entrada. Devuelve el código de salida del proceso.

    Con `demo` (opción `--demo`), una base vacía se llena con el catálogo y los dos usuarios
    de ejemplo, con sus PIN publicados en el manual. **Solo para demostraciones.** Sin ella, una
    instalación nueva arranca vacía y pide crear al administrador: así ningún PIN publicado
    sirve en una tienda de verdad, y los productos de ejemplo no se mezclan con los reales.
    Sobre una base que ya tiene datos no cambia nada: el ejemplo solo se carga si está vacía.
    """
    from .utils.logging_setup import configurar

    config.asegurar_directorios()
    configurar()
    errores.instalar()

    app = _crear_aplicacion()

    candado = tomar_candado()
    if candado is None:
        _avisar_ya_abierto()
        return 0

    try:
        red = config_red.cargar()
        _logger.info("Modo de funcionamiento: %s", red.modo)

        if red.modo is Modo.CAJA:
            return _ejecutar_como_caja(app, red)
        return _ejecutar_con_base_local(app, red, demo)
    finally:
        candado.unlock()


def _ejecutar_con_base_local(
    app: QApplication, red: config_red.ConfiguracionRed, demo: bool = False
) -> int:
    """Modo suelto y modo servidor: este PC es dueño de la base de datos.

    La única diferencia entre los dos es si además se levanta el servidor para que otra caja
    pueda conectarse. La interfaz es idéntica y habla con una `SesionLocal` en ambos casos,
    de modo que **la caja principal nunca depende de la red**, ni siquiera de la suya.
    """
    # El respaldo se hace antes de abrir la base: si el archivo estuviera dañado, al menos
    # queda una copia del estado previo a que este arranque lo toque. Solo aquí: en modo caja
    # no hay base propia, y los respaldos son cosa del servidor (condición 5 de D-015).
    crear_respaldo()

    try:
        conexion = abrir_base_datos(
            con_datos_demo=demo, compartida_entre_hilos=red.modo is Modo.SERVIDOR
        )
    except Exception as error:  # noqa: BLE001 - aquí sí queremos atrapar cualquier cosa
        # Sin base de datos no hay nada que hacer, pero el usuario merece saber por qué en
        # lugar de ver una ventana que nunca aparece.
        _logger.exception("No se pudo abrir la base de datos")
        QMessageBox.critical(
            None,
            "No se pudo iniciar",
            "No fue posible abrir la base de datos.\n\n"
            f"{error}\n\nUbicación: {config.ruta_base_datos()}",
        )
        return 1

    # La sesión lleva el nombre de esta caja, con el que firma sus ventas (fase 16). Ninguna
    # pantalla tiene que saber de cajas: el dato se pone aquí una vez y viaja solo.
    sesion = SesionLocal(conexion, caja=red.caja)
    _logger.info("Esta caja firma sus ventas como: %s", red.caja)
    servidor: ServidorTienda | None = None

    if red.modo is Modo.SERVIDOR:
        try:
            servidor = ServidorTienda(sesion, puerto=red.puerto)
            servidor.iniciar()
        except OSError as error:
            # El puerto ocupado casi siempre significa que el programa ya está abierto. Se
            # avisa y se sigue: esta caja tiene que poder vender igual, aunque la segunda se
            # quede sin servicio. Dejar de vender por esto sería mucho peor que el problema.
            servidor = None
            _logger.exception("No se pudo abrir el puerto %s", red.puerto)
            QMessageBox.warning(
                None,
                "La segunda caja no podrá conectarse",
                f"No se pudo abrir el puerto {red.puerto}.\n\n{error}\n\n"
                "Esta caja funciona con normalidad, pero la segunda no podrá conectarse "
                "hasta resolverlo. Compruebe que el programa no esté ya abierto.",
            )

    codigo = 0
    try:
        usuario = _iniciar_sesion(sesion, conexion)
        if usuario is _CANCELADO:
            # Cerró la ventana de acceso: se sale sin ruido, sin ventana huérfana.
            return 0

        ventana = VentanaPrincipal(sesion)
        ventana.establecer_usuario(usuario)
        ventana.show()
        ventana.mostrar_venta()
        ventana.proponer_apertura()

        codigo = app.exec()
    finally:
        if servidor is not None:
            servidor.detener()
        # Respaldo también AL CERRAR, y no solo al arrancar. El respaldo de arranque copia el
        # estado *anterior* a la sesión que empieza: quien abre el programa, carga su catálogo
        # entero y cierra, se queda con cero respaldos de ese trabajo —y en el primer arranque
        # de todos ni siquiera hay base que copiar. Es justo el día que más duele.
        crear_respaldo()
        cerrar_limpiamente(conexion)
        conexion.close()

    _logger.info("Aplicación cerrada con código %s", codigo)
    return codigo


def _esperar_al_servidor(sesion: SesionRemota, red: config_red.ConfiguracionRed) -> bool:
    """Espera a que la caja principal esté disponible, con una barra que se puede cancelar.

    El caso que resuelve es el de todas las mañanas: se encienden los dos PC a la vez y la
    caja secundaria llega antes de que la principal haya terminado de arrancar. Esperar un
    poco convierte ese arranque en algo que no necesita a nadie, que es justo el objetivo.

    Devuelve True si conectó. Si se agota la espera o el cajero cancela, devuelve False y el
    que llama se encarga de preguntar qué hacer.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QProgressDialog

    limite = time.monotonic() + config.ESPERA_SERVIDOR_AL_ARRANCAR_S

    dialogo = QProgressDialog(
        f"Conectando con la caja principal ({red.servidor_host})…\n\n"
        "Si acaba de encender los equipos, espere unos segundos.",
        "Cancelar",
        0,
        0,
    )
    dialogo.setWindowTitle(config.NOMBRE_COMERCIAL)
    dialogo.setWindowModality(Qt.WindowModality.ApplicationModal)
    # Que no aparezca y desaparezca en el caso normal, que es conectar a la primera.
    dialogo.setMinimumDuration(1200)

    try:
        while time.monotonic() < limite:
            try:
                sesion.comprobar_compatibilidad()
                return True
            except VersionIncompatible:
                # No se arregla esperando. Se deja al bucle de fuera, que lo explica.
                return False
            except ServidorNoDisponible:
                pass

            QApplication.processEvents()
            if dialogo.wasCanceled():
                return False
    finally:
        dialogo.close()

    return False


def _conectar_reintentando(sesion: SesionRemota, red: config_red.ConfiguracionRed) -> bool:
    """Intenta conectar con la caja principal, ofreciendo reintentar. Devuelve si lo logró.

    Existe por un problema de la vida real y no de diseño: al abrir la tienda por la mañana,
    la caja secundaria se enciende antes de que alguien haya abierto el programa en la
    principal. Sin esto, el cajero recibe un error, el programa se cierra, y tiene que volver
    a lanzarlo cuando la otra caja esté lista. Con esto, deja el aviso en pantalla, avisa al
    encargado y pulsa "Reintentar" cuando la principal ya esté abierta.

    Una versión incompatible **no** se reintenta: no se arregla esperando, se arregla
    actualizando los dos equipos (condición 3 de D-015).
    """
    # Primero se espera en silencio: si las dos cajas se encienden a la vez, la principal
    # tarda unos segundos en tener el programa abierto y el servidor escuchando. Sin esta
    # espera, la secundaria mostraría un error justo en el arranque normal de cada mañana,
    # y el objetivo es que encender el PC baste para trabajar.
    if _esperar_al_servidor(sesion, red):
        return True

    while True:
        try:
            sesion.comprobar_compatibilidad()
            return True
        except VersionIncompatible as error:
            _logger.error("Versiones incompatibles: %s", error)
            QMessageBox.critical(None, "Las dos cajas tienen versiones distintas", str(error))
            return False
        except ServidorNoDisponible as error:
            _logger.warning("Sin conexión con el servidor: %s", error)
            # Fase 28: si la culpa es de este equipo (perdió su dirección del cable), se dice,
            # para no mandar a revisar la principal cuando está bien.
            propio = diagnostico.motivo_local(red.servidor_host)
            if propio:
                consejo = (
                    f"{propio}\n\nSi no se arregla solo en unos minutos, el encargado lo "
                    "arregla con PROTEGER-RED.bat del pendrive. Después pulse Reintentar."
                )
            else:
                consejo = (
                    "Compruebe que el programa esté abierto en la caja principal y que este "
                    "equipo tenga red. Después pulse Reintentar."
                )
            respuesta = QMessageBox.warning(
                None,
                "La caja principal no responde",
                f"{error}\n\n"
                f"Se busca en: {red.servidor_host}:{red.puerto}\n\n"
                f"{consejo}",
                QMessageBox.StandardButton.Retry | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Retry,
            )
            if respuesta != QMessageBox.StandardButton.Retry:
                return False


def _ejecutar_como_caja(app: QApplication, red: config_red.ConfiguracionRed) -> int:
    """Caja secundaria: aquí no hay base de datos, todo se le pide al servidor.

    La compatibilidad se comprueba **antes** de mostrar nada (condición 3 de D-015): trabajar
    contra un servidor de otra versión es la forma silenciosa de corromper datos. Y si no se
    puede conectar, se dice claramente y no se abre la caja, porque vender sin ver el stock
    real descuadraría el inventario (condición 4: sin modo desconectado).
    """
    if not red.servidor_host:
        QMessageBox.critical(
            None,
            "Falta configurar la caja principal",
            "Este equipo está configurado como caja secundaria, pero no se indicó la "
            "dirección de la caja principal.\n\nRevise el archivo:\n"
            f"{config.archivo_configuracion_red()}",
        )
        return 1

    sesion = SesionRemota(red.servidor_host, red.puerto, caja=red.caja)
    _logger.info("Esta caja firma sus ventas como: %s", red.caja)
    if not _conectar_reintentando(sesion, red):
        return 1

    _logger.info("Conectada a la caja principal en %s:%s", red.servidor_host, red.puerto)

    usuario = _iniciar_sesion(sesion)
    if usuario is _CANCELADO:
        return 0

    ventana = VentanaPrincipal(sesion)
    ventana.establecer_usuario(usuario)
    ventana.show()
    ventana.mostrar_venta()
    ventana.proponer_apertura()

    codigo = app.exec()
    _logger.info("Aplicación cerrada con código %s", codigo)
    return codigo
