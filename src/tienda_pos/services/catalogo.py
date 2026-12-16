"""Consulta y administración del catálogo de productos.

Aquí vive el corazón de lo que pidió el cliente: dado un código de barras, encontrar el
producto y su precio.
"""

from __future__ import annotations

import re
import sqlite3

from .. import config
from ..db.connection import escribir_meta, leer_meta, transaccion
from ..domain.errors import (
    CodigoInvalido,
    DatosInvalidos,
    ProductoDeBaja,
    ProductoDuplicado,
    ProductoNoEncontrado,
)
from ..domain.models import Categoria, Producto, Proveedor, Usuario
from ..repositories import categorias as repo_categorias
from ..repositories import codigos as repo_codigos
from ..repositories import productos as repo_productos
from ..repositories import proveedores as repo_proveedores
from ..utils import codigo_barras as cb

#: Dónde se guarda el recargo por cajetilla (fase 26). En la base y no en las preferencias de
#: cada PC: tiene que ser el mismo en las dos cajas, y lo aplica el servidor.
CLAVE_RECARGO_CIGARRO = "recargo_cigarro_tarjeta_clp"

# Límite defensivo para el nombre: evita que un pegado accidental de un texto enorme
# desfigure la tabla del carrito.
_NOMBRE_LONGITUD_MAX = 120


def consultar_por_codigo(
    conexion: sqlite3.Connection, codigo: str, registrar_faltante: bool = True
) -> Producto:
    """Busca un producto por su código de barras.

    Args:
        codigo: lo que llegó del lector o del teclado, sin limpiar.
        registrar_faltante: si es True, un código inexistente se anota para que el dueño lo
            revise más tarde. Se desactiva en las pantallas de administración, donde buscar
            un código que no existe es parte del trabajo normal y no un incidente.

    Raises:
        CodigoInvalido: el código está vacío o tiene caracteres imposibles.
        ProductoNoEncontrado: el código es válido pero no está en el catálogo.
        ProductoDeBaja: el código es de un producto dado de baja (fase 29). Es un
            `ProductoNoEncontrado`, pero dice de qué producto era.
    """
    if not cb.es_valido(codigo):
        raise CodigoInvalido(codigo.strip())

    limpio = cb.normalizar(codigo)
    producto = repo_productos.obtener_por_codigo(conexion, limpio)
    if producto is None:
        if registrar_faltante:
            # En su propia transacción: dejar constancia del código no encontrado no debe
            # arrastrar ni verse afectado por lo que esté haciendo la venta en curso.
            with transaccion(conexion):
                repo_codigos.registrar(conexion, limpio)
        de_baja = repo_productos.obtener_por_codigo(conexion, limpio, incluir_inactivos=True)
        if de_baja is not None:
            raise ProductoDeBaja(limpio, de_baja.nombre)
        raise ProductoNoEncontrado(limpio)

    return producto


def buscar_por_nombre(conexion: sqlite3.Connection, texto: str) -> list[Producto]:
    """Búsqueda parcial por nombre, para cuando el código no se puede leer.

    Con menos de dos caracteres devuelve una lista vacía en lugar de medio catálogo: una
    lista de cuatrocientos resultados no le sirve a nadie en una caja.
    """
    texto = texto.strip()
    if len(texto) < 2:
        return []
    return repo_productos.buscar_por_nombre(conexion, texto)


# --------------------------------------------------------------------------- categorías
#: Dónde se guarda el mínimo de stock del informe de reposición (fase 32). En la base, como el
#: recargo: tiene que ser el mismo en las dos cajas.
CLAVE_STOCK_MINIMO = "stock_minimo_reposicion"


def listar_categorias(conexion: sqlite3.Connection) -> list[Categoria]:
    return repo_categorias.listar(conexion)


def _nombre_de_categoria(nombre: str) -> str:
    limpio = " ".join(str(nombre).split())
    if not limpio:
        raise DatosInvalidos("Escriba el nombre de la categoría.")
    if len(limpio) > config.CATEGORIA_LARGO_MAX:
        raise DatosInvalidos(
            f"El nombre de la categoría no puede pasar de {config.CATEGORIA_LARGO_MAX} letras."
        )
    return limpio


def _categoria_existente(conexion: sqlite3.Connection, categoria_id: object) -> Categoria:
    if not isinstance(categoria_id, int) or isinstance(categoria_id, bool):
        raise DatosInvalidos("Elija una categoría.")
    categoria = repo_categorias.obtener(conexion, categoria_id)
    if categoria is None:
        raise DatosInvalidos("Esa categoría ya no existe. Se actualizó la lista.")
    return categoria


def crear_categoria(conexion: sqlite3.Connection, usuario: Usuario | None, nombre: str) -> Categoria:
    """Una categoría nueva (fase 32). Cualquier empleado con sesión, como los productos (D-038).

    Raises:
        DatosInvalidos: nombre vacío, demasiado largo o repetido (sin distinguir mayúsculas).
    """
    from .auth import exigir_sesion

    exigir_sesion(usuario, "crear categorías")
    with transaccion(conexion):
        return repo_categorias.crear(conexion, _nombre_de_categoria(nombre))


def renombrar_categoria(
    conexion: sqlite3.Connection, usuario: Usuario | None, categoria_id: int, nombre: str
) -> None:
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar categorías")
    with transaccion(conexion):
        _categoria_existente(conexion, categoria_id)
        repo_categorias.renombrar(conexion, categoria_id, _nombre_de_categoria(nombre))


def eliminar_categoria(conexion: sqlite3.Connection, usuario: Usuario | None, categoria_id: int) -> None:
    """Borra la categoría. Sus productos quedan sin categoría; no se borra ninguno."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "borrar categorías")
    with transaccion(conexion):
        _categoria_existente(conexion, categoria_id)
        repo_categorias.eliminar(conexion, categoria_id)


def asignar_categoria(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    producto_ids: list[int],
    categoria_id: int | None,
) -> None:
    """Pone una categoría, o ninguna con None, a uno o varios productos de una vez.

    De a varios porque el catálogo de la tienda tiene unos mil productos sin categoría: de a
    uno, ordenarlo no lo haría nadie.
    """
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar la categoría de los productos")
    ids = [i for i in producto_ids if isinstance(i, int) and not isinstance(i, bool)]
    if not ids or len(ids) != len(producto_ids):
        raise DatosInvalidos("Seleccione los productos.")
    with transaccion(conexion):
        if categoria_id is not None:
            _categoria_existente(conexion, categoria_id)
        repo_productos.asignar_categoria(conexion, ids, categoria_id)


def stock_minimo(conexion: sqlite3.Connection) -> int:
    """Con cuántas unidades o menos un producto sale en el informe de reposición (fase 32)."""
    valor = leer_meta(conexion, CLAVE_STOCK_MINIMO)
    try:
        minimo = int(valor) if valor not in (None, "") else config.STOCK_MINIMO_DEFECTO
    except ValueError:
        return config.STOCK_MINIMO_DEFECTO
    return minimo if 0 <= minimo <= config.STOCK_MINIMO_MAXIMO else config.STOCK_MINIMO_DEFECTO


def fijar_stock_minimo(conexion: sqlite3.Connection, usuario: Usuario | None, minimo: int) -> None:
    """Cambia el mínimo para todo el catálogo. Cualquier empleado con sesión: solo cambia un
    informe, no lo que paga nadie."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar el mínimo de stock")
    if isinstance(minimo, bool) or not isinstance(minimo, int):
        raise DatosInvalidos("El mínimo debe ser un número de unidades.")
    if not 0 <= minimo <= config.STOCK_MINIMO_MAXIMO:
        raise DatosInvalidos("El mínimo debe ser un número de unidades, de 0 en adelante.")
    with transaccion(conexion):
        escribir_meta(conexion, CLAVE_STOCK_MINIMO, str(minimo))


def fijar_stock_minimo_de(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    producto_ids: list[int],
    minimo: int | None,
) -> None:
    """El mínimo propio de uno o varios productos (fase 32); None vuelve al general.

    Lo pidió el cliente: cada producto con el suyo, porque 5 latas no es lo mismo que 5 cajetillas.
    """
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar el mínimo de stock")
    ids = [i for i in producto_ids if isinstance(i, int) and not isinstance(i, bool)]
    if not ids or len(ids) != len(producto_ids):
        raise DatosInvalidos("Seleccione los productos.")
    if minimo is not None:
        if isinstance(minimo, bool) or not isinstance(minimo, int):
            raise DatosInvalidos("El mínimo debe ser un número de unidades.")
        if not 0 <= minimo <= config.STOCK_MINIMO_MAXIMO:
            raise DatosInvalidos("El mínimo debe ser un número de unidades, de 0 en adelante.")
    with transaccion(conexion):
        repo_productos.fijar_stock_minimo(conexion, ids, minimo)


def productos_para_reponer(conexion: sqlite3.Connection) -> list[Producto]:
    """Lo que tiene el mínimo o menos, para el informe de reposición (fase 32)."""
    return repo_productos.para_reponer(conexion, stock_minimo(conexion))


# --------------------------------------------------------------------------- proveedores
def listar_proveedores(conexion: sqlite3.Connection) -> list[Proveedor]:
    return repo_proveedores.listar(conexion)


_CORREO = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _una_linea(valor: object, largo: int, que: str) -> str:
    limpio = " ".join(str(valor or "").split())
    if len(limpio) > largo:
        raise DatosInvalidos(f"{que} no puede pasar de {largo} caracteres.")
    return limpio


def _datos_de_proveedor(
    nombre: str,
    telefono: str = "",
    contacto: str = "",
    correo: str = "",
    descripcion: str = "",
) -> Proveedor:
    """Limpia y comprueba la ficha. Todo es opcional menos el nombre (fase 34)."""
    limpio = " ".join(str(nombre or "").split())
    if not limpio:
        raise DatosInvalidos("Escriba el nombre del proveedor.")
    if len(limpio) > config.PROVEEDOR_LARGO_MAX:
        raise DatosInvalidos(
            f"El nombre del proveedor no puede pasar de {config.PROVEEDOR_LARGO_MAX} letras."
        )
    correo_limpio = _una_linea(correo, config.CORREO_LARGO_MAX, "El correo")
    if correo_limpio and not _CORREO.fullmatch(correo_limpio):
        raise DatosInvalidos("El correo no parece válido. Revíselo o déjelo en blanco.")
    # La descripción conserva sus saltos de línea, sin espacios sobrantes ni líneas vacías de más.
    lineas = [" ".join(linea.split()) for linea in str(descripcion or "").splitlines()]
    texto = "\n".join(lineas).strip()
    while "\n\n\n" in texto:
        texto = texto.replace("\n\n\n", "\n\n")
    if len(texto) > config.DESCRIPCION_PROVEEDOR_LARGO_MAX:
        raise DatosInvalidos(
            f"La descripción no puede pasar de {config.DESCRIPCION_PROVEEDOR_LARGO_MAX} caracteres."
        )
    return Proveedor(
        nombre=limpio,
        telefono=_una_linea(telefono, config.TELEFONO_LARGO_MAX, "El teléfono"),
        contacto=_una_linea(contacto, config.CONTACTO_LARGO_MAX, "El contacto"),
        correo=correo_limpio,
        descripcion=texto,
    )


def _es_id(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _proveedor_existente(conexion: sqlite3.Connection, proveedor_id: object) -> Proveedor:
    if not _es_id(proveedor_id):
        raise DatosInvalidos("Elija un proveedor.")
    proveedor = repo_proveedores.obtener(conexion, proveedor_id)
    if proveedor is None:
        raise DatosInvalidos("Ese proveedor ya no existe. Se actualizó la lista.")
    return proveedor


def _ids_de_productos(conexion: sqlite3.Connection, producto_ids: list[int]) -> list[int]:
    ids = [i for i in producto_ids if _es_id(i)]
    if not ids or len(ids) != len(producto_ids):
        raise DatosInvalidos("Seleccione los productos.")
    if len(repo_proveedores.productos_existentes(conexion, ids)) != len(set(ids)):
        raise DatosInvalidos("Uno de los productos ya no existe. Se actualizó la lista.")
    return ids


def crear_proveedor(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    nombre: str,
    telefono: str = "",
    contacto: str = "",
    correo: str = "",
    descripcion: str = "",
) -> Proveedor:
    """Un proveedor nuevo (fase 33). Cualquier empleado con sesión, como los productos (D-038).

    Raises:
        DatosInvalidos: nombre vacío, demasiado largo o repetido (sin distinguir mayúsculas), o
            un correo que no lo parece.
    """
    from .auth import exigir_sesion

    exigir_sesion(usuario, "crear proveedores")
    datos = _datos_de_proveedor(nombre, telefono, contacto, correo, descripcion)
    with transaccion(conexion):
        return repo_proveedores.crear(conexion, datos)


def editar_proveedor(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    proveedor_id: int,
    nombre: str,
    telefono: str = "",
    contacto: str = "",
    correo: str = "",
    descripcion: str = "",
) -> None:
    """Cambia la ficha entera: lo que llegue vacío queda vacío."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar proveedores")
    datos = _datos_de_proveedor(nombre, telefono, contacto, correo, descripcion)
    with transaccion(conexion):
        _proveedor_existente(conexion, proveedor_id)
        repo_proveedores.editar(conexion, proveedor_id, datos)


def eliminar_proveedor(conexion: sqlite3.Connection, usuario: Usuario | None, proveedor_id: int) -> None:
    """Borra el proveedor. Sus productos se quedan, sin él; no se borra ninguno."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "borrar proveedores")
    with transaccion(conexion):
        _proveedor_existente(conexion, proveedor_id)
        repo_proveedores.eliminar(conexion, proveedor_id)


def vinculos_de_proveedores(conexion: sqlite3.Connection) -> list[tuple[int, int]]:
    """Los pares (producto, proveedor) de todo el catálogo activo, en una sola consulta: la
    pantalla Productos los cruza con su lista sin preguntar producto por producto (fase 23)."""
    return repo_proveedores.vinculos(conexion)


def fijar_proveedores_de(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    producto_id: int,
    proveedor_ids: list[int],
) -> None:
    """Deja a un producto con exactamente esos proveedores (los del formulario); [] lo deja sin
    ninguno."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar los proveedores de un producto")
    if not isinstance(proveedor_ids, list) or not all(_es_id(p) for p in proveedor_ids):
        raise DatosInvalidos("Elija los proveedores de la lista.")
    with transaccion(conexion):
        _ids_de_productos(conexion, [producto_id])
        for proveedor_id in set(proveedor_ids):
            _proveedor_existente(conexion, proveedor_id)
        repo_proveedores.fijar_de_producto(conexion, producto_id, proveedor_ids)


def fijar_productos_de_proveedor(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    proveedor_id: int,
    producto_ids: list[int],
) -> None:
    """Deja a un proveedor con exactamente esos productos (fase 34): lo que se marca en la
    pantalla Proveedores. [] lo deja sin ninguno; los productos no se tocan."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar los productos de un proveedor")
    if not isinstance(producto_ids, list) or not all(_es_id(p) for p in producto_ids):
        raise DatosInvalidos("Elija los productos de la lista.")
    with transaccion(conexion):
        _proveedor_existente(conexion, proveedor_id)
        if producto_ids:
            _ids_de_productos(conexion, producto_ids)
        repo_proveedores.fijar_productos_de(conexion, proveedor_id, producto_ids)


def vincular_proveedor(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    producto_ids: list[int],
    proveedor_id: int,
    quitar: bool = False,
) -> None:
    """Agrega un proveedor a varios productos de una vez, o se lo quita con `quitar`.

    No toca los otros proveedores de cada producto: agregar "Coca Cola" a diez bebidas no les
    quita el mayorista que ya tenían.
    """
    from .auth import exigir_sesion

    exigir_sesion(usuario, "cambiar los proveedores de los productos")
    with transaccion(conexion):
        ids = _ids_de_productos(conexion, producto_ids)
        _proveedor_existente(conexion, proveedor_id)
        if quitar:
            repo_proveedores.desvincular(conexion, ids, proveedor_id)
        else:
            repo_proveedores.vincular(conexion, ids, proveedor_id)


#: Cuántos días de ventas ordenan los accesos rápidos por peso (fase 31).
DIAS_ACCESOS_RAPIDOS = 30


def productos_por_peso(conexion: sqlite3.Connection) -> list[Producto]:
    """Los productos que se venden por peso, para los accesos rápidos de la venta (fase 31).

    Los más vendidos del último mes primero, así el pan queda al principio sin que nadie lo
    configure. Una consulta propia y no `listar` filtrado en la pantalla: en la caja 2 cada
    lista cruza la red, y traer el catálogo entero para quedarse con veinte productos es justo
    lo que congelaba la caja principal en septiembre (fase 23).
    """
    from datetime import datetime, timedelta

    desde = datetime.now() - timedelta(days=DIAS_ACCESOS_RAPIDOS)
    return repo_productos.por_peso_mas_vendidos(conexion, desde.strftime("%Y-%m-%d %H:%M:%S"))


def listar(conexion: sqlite3.Connection, incluir_inactivos: bool = False) -> list[Producto]:
    return repo_productos.listar(conexion, incluir_inactivos=incluir_inactivos)


def _codigo_interno(conexion: sqlite3.Connection) -> str:
    """Un código para un producto que no trae código de barras, como el pan (D-037).

    Siete cifras que empiezan por el prefijo de uso interno: "2000001", "2000002"... Cortas, para
    poder teclearlas si hace falta, y distintas de cualquier EAN de fábrica, que tienen 8 o 13.
    """
    prefijo = config.PREFIJO_CODIGO_INTERNO
    ultimo = repo_productos.ultimo_codigo_interno(conexion, prefijo)
    siguiente = int(ultimo[len(prefijo):]) + 1 if ultimo else 1
    while True:
        codigo = f"{prefijo}{siguiente:06d}"
        if repo_productos.obtener_por_codigo(conexion, codigo, incluir_inactivos=True) is None:
            return codigo
        siguiente += 1


def _validar_datos(
    codigo: str, nombre: str, precio_clp: int, stock: int, stock_anterior: int | None = None
) -> tuple[str, str]:
    if not cb.es_valido(codigo):
        raise DatosInvalidos("El código de barras no es válido.")
    nombre = nombre.strip()
    if not nombre:
        raise DatosInvalidos("El nombre del producto no puede estar vacío.")
    if len(nombre) > _NOMBRE_LONGITUD_MAX:
        raise DatosInvalidos(f"El nombre no puede superar los {_NOMBRE_LONGITUD_MAX} caracteres.")
    if precio_clp < 0:
        raise DatosInvalidos("El precio no puede ser negativo.")
    # Un stock negativo sale de vender sin stock (D-009). Se acepta si no baja del que había:
    # igual, para poder cambiarle el precio a ese producto, o más alto, porque entró mercadería
    # y el -3 pasa a -1 (fase 22). Lo que no se puede es escribir uno negativo de la nada.
    if stock < 0 and (stock_anterior is None or stock < stock_anterior):
        raise DatosInvalidos("El stock no puede ser negativo.")
    return cb.normalizar(codigo), nombre


def _validar_cigarro(por_peso: bool, es_cigarro: bool) -> None:
    """El recargo es por cajetilla: un producto por peso no tiene cajetillas que contar."""
    if por_peso and es_cigarro:
        raise DatosInvalidos("Un cigarro se vende por unidad, no por peso.")


def recargo_cigarro(conexion: sqlite3.Connection) -> int:
    """Lo que se suma por cada cajetilla de cigarros pagada con débito o crédito (D-040).

    Mientras el administrador no fije otro, el que pidió el cliente: $500. Un valor ilegible en
    la base vuelve a ese y no tumba el cobro.
    """
    valor = leer_meta(conexion, CLAVE_RECARGO_CIGARRO)
    try:
        monto = int(valor) if valor not in (None, "") else config.RECARGO_CIGARRO_DEFECTO_CLP
    except ValueError:
        return config.RECARGO_CIGARRO_DEFECTO_CLP
    return monto if 0 <= monto <= config.RECARGO_CIGARRO_MAXIMO_CLP else config.RECARGO_CIGARRO_DEFECTO_CLP


def fijar_recargo_cigarro(
    conexion: sqlite3.Connection, admin: Usuario | None, monto_clp: int
) -> None:
    """Cambia el recargo por cajetilla. Solo administradores: cambia lo que pagan los clientes.

    Cero lo apaga. Vale para las dos cajas desde la próxima venta.
    """
    from .auth import exigir_admin

    exigir_admin(admin, "cambiar el recargo de los cigarros")
    if isinstance(monto_clp, bool) or not isinstance(monto_clp, int):
        raise DatosInvalidos("El recargo debe ser un monto en pesos, sin decimales.")
    if not 0 <= monto_clp <= config.RECARGO_CIGARRO_MAXIMO_CLP:
        raise DatosInvalidos(
            f"El recargo debe estar entre $0 y ${config.RECARGO_CIGARRO_MAXIMO_CLP:,}.".replace(",", ".")
        )
    with transaccion(conexion):
        escribir_meta(conexion, CLAVE_RECARGO_CIGARRO, str(monto_clp))


def crear_producto(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    codigo: str,
    nombre: str,
    precio_clp: int,
    stock: int = 0,
    por_peso: bool = False,
    es_cigarro: bool = False,
    reactivar: bool = False,
) -> Producto:
    """Da de alta un producto. Cualquier usuario con sesión (D-038).

    Si el código es de un producto **dado de baja** (fase 29), no se crea otro: se levanta
    `ProductoDeBaja`, que dice de cuál, y la pantalla pregunta si activarlo. Con `reactivar`, ese
    mismo producto vuelve a estar a la venta con los datos que se escribieron ahora. Es el mismo
    registro, así que sus ventas pasadas siguen siendo suyas.

    Con `es_cigarro` (fase 26, D-040), cada unidad pagada con tarjeta lleva el recargo de
    `recargo_cigarro`. Un cigarro no se vende por peso.

    Con `por_peso` (D-037), `precio_clp` es el precio del kilo y `stock` son gramos. Sin código
    de barras, el sistema le da uno interno: el pan no trae etiqueta y se vende buscándolo.

    Raises:
        DatosInvalidos, ProductoDuplicado, ProductoDeBaja
    """
    from .auth import exigir_sesion  # importación local: evita un ciclo entre servicios

    exigir_sesion(usuario, "crear productos")
    with transaccion(conexion):
        if not cb.normalizar(codigo):
            codigo = _codigo_interno(conexion)
        codigo, nombre = _validar_datos(codigo, nombre, precio_clp, stock)
        _validar_cigarro(bool(por_peso), bool(es_cigarro))

        ocupado = repo_productos.obtener_por_codigo(conexion, codigo, incluir_inactivos=True)
        if ocupado is not None and ocupado.activo:
            raise ProductoDuplicado(codigo, ocupado.nombre)
        if ocupado is not None:
            if not reactivar:
                raise ProductoDeBaja(codigo, ocupado.nombre)
            ocupado.nombre = nombre
            ocupado.precio_clp = precio_clp
            ocupado.stock = stock
            ocupado.por_peso = bool(por_peso)
            ocupado.es_cigarro = bool(es_cigarro)
            ocupado.activo = True
            repo_productos.actualizar(conexion, ocupado)
            repo_codigos.marcar_resuelto(conexion, codigo)
            return ocupado

        producto = repo_productos.crear(
            conexion,
            Producto(
                codigo_barras=codigo,
                nombre=nombre,
                precio_clp=precio_clp,
                stock=stock,
                por_peso=bool(por_peso),
                es_cigarro=bool(es_cigarro),
            ),
        )
        # Si este código estaba en la lista de "no encontrados", ya dejó de estarlo.
        repo_codigos.marcar_resuelto(conexion, codigo)
    return producto


def actualizar_producto(
    conexion: sqlite3.Connection,
    usuario: Usuario | None,
    producto_id: int,
    codigo: str,
    nombre: str,
    precio_clp: int,
    stock: int | None,
    por_peso: bool | None = None,
    es_cigarro: bool | None = None,
) -> Producto:
    """Modifica un producto existente, precio y stock incluidos. Cualquier usuario con sesión
    (D-038).

    `por_peso` None lo deja como estaba. Cambiarlo no toca las ventas pasadas: cada línea
    guarda si se vendió por peso.

    `stock` None también lo deja como está **en la base en este momento**, y es lo que debe
    mandar quien no lo cambió. El formulario se abre con el stock de cuando se cargó la lista;
    si lo devolviera tal cual, cambiarle el precio a un producto borraría lo que las cajas
    vendieron mientras tanto (fase 22). Por eso el producto se lee dentro de la transacción.
    """
    from .auth import exigir_sesion

    exigir_sesion(usuario, "modificar productos")
    with transaccion(conexion):
        existente = repo_productos.obtener_por_id(conexion, producto_id)
        if existente is None:
            raise DatosInvalidos("El producto que intenta modificar ya no existe.")
        if not cb.normalizar(codigo):
            codigo = existente.codigo_barras
        if stock is None:
            stock = existente.stock
        codigo, nombre = _validar_datos(codigo, nombre, precio_clp, stock, existente.stock)
        if codigo != existente.codigo_barras:
            # Fase 29: si el código nuevo ya lo tiene otro, que el mensaje diga cuál. Si ese
            # otro está dado de baja no aparece en ninguna lista, y "ya existe" no se entendía.
            ocupado = repo_productos.obtener_por_codigo(conexion, codigo, incluir_inactivos=True)
            if ocupado is not None and ocupado.activo:
                raise ProductoDuplicado(codigo, ocupado.nombre)
            if ocupado is not None:
                raise DatosInvalidos(
                    f"El código {codigo} es de «{ocupado.nombre}», que está dado de baja. "
                    "Para usar ese código, cree un producto nuevo con él: el programa "
                    "ofrecerá activarlo."
                )
        if por_peso is not None:
            existente.por_peso = bool(por_peso)
        # None lo deja como estaba, como `por_peso`: quien no sabe de cigarros no lo borra.
        if es_cigarro is not None:
            existente.es_cigarro = bool(es_cigarro)
        _validar_cigarro(existente.por_peso, existente.es_cigarro)

        existente.codigo_barras = codigo
        existente.nombre = nombre
        existente.precio_clp = precio_clp
        existente.stock = stock
        repo_productos.actualizar(conexion, existente)
    return existente


def desactivar_producto(
    conexion: sqlite3.Connection, usuario: Usuario | None, producto_id: int
) -> None:
    """Da de baja un producto sin borrarlo, para no romper el historial de ventas."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "eliminar productos")
    with transaccion(conexion):
        repo_productos.desactivar(conexion, producto_id)


def codigos_pendientes(conexion: sqlite3.Connection, usuario: Usuario | None):
    """Códigos escaneados que aún no existen en el catálogo. Cualquier usuario con sesión."""
    from .auth import exigir_sesion

    exigir_sesion(usuario, "ver los códigos pendientes")
    return repo_codigos.listar_pendientes(conexion)
