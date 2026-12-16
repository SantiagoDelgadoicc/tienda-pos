"""Por qué la caja secundaria no llega a la principal, cuando la causa está en este equipo.

Nace del 2026-10-21 (fase 28): el PC 2 amaneció con la dirección `169.254.187.210` en el
cable en vez de `192.168.50.2`, y el aviso decía "compruebe que el programa esté abierto en
la caja principal". En la tienda revisaron la principal, que estaba bien, y se perdió la
mañana. Si este equipo no tiene ninguna dirección en la red de la principal, el problema es
de este equipo, y el aviso tiene que decirlo.

Sin Qt, como todo lo que no es pantalla: se prueba sin abrir ventanas.
"""

from __future__ import annotations

import ipaddress
import logging
import socket

_logger = logging.getLogger(__name__)


def direcciones_locales() -> list[str]:
    """Las direcciones IPv4 de este equipo, las de todas las tarjetas conectadas.

    Se piden por el nombre del propio equipo, que Windows resuelve sin preguntar a ningún
    DNS. Si algo falla, lista vacía: un diagnóstico nunca debe romper el aviso que acompaña.
    """
    try:
        nombre = socket.gethostname()
        datos = socket.getaddrinfo(nombre, None, family=socket.AF_INET)
    except OSError:
        return []
    vistas: list[str] = []
    for *_, direccion in datos:
        ip = str(direccion[0])
        if ip not in vistas:
            vistas.append(ip)
    return vistas


def motivo_local(servidor_host: str, locales: list[str] | None = None) -> str | None:
    """Si este equipo no puede estar en la red de la principal, por qué. None si parece que sí.

    Solo opina cuando la principal está dada por número (`192.168.50.1`, como en la tienda):
    con un nombre no se sabe su red sin preguntar a un DNS. Supone redes /24, que es como las
    deja el kit de instalación.
    """
    try:
        servidor = ipaddress.IPv4Address(servidor_host.strip())
    except ValueError:
        return None
    if servidor.is_loopback:
        return None
    red = ipaddress.IPv4Network(f"{servidor}/24", strict=False)
    if locales is None:
        locales = direcciones_locales()

    propias = []
    for texto in locales:
        try:
            propias.append(ipaddress.IPv4Address(texto))
        except ValueError:
            continue
    if not propias or any(ip in red for ip in propias):
        # Sin datos no se acusa a nadie; con una dirección en la red, el problema está en otro lado.
        return None

    automaticas = [str(ip) for ip in propias if ip.is_link_local]
    prefijo = str(red.network_address).rsplit(".", 1)[0]
    if automaticas:
        motivo = (
            f"Este equipo perdió su dirección del cable: tiene {automaticas[0]}, que Windows "
            f"pone sola cuando la tarjeta no tiene dirección fija, y debería tener una "
            f"{prefijo}.x. El problema está en este equipo, no en la caja principal."
        )
    else:
        motivo = (
            f"Este equipo no tiene ninguna dirección en la red de la caja principal "
            f"({prefijo}.x): o el cable está suelto, o este equipo perdió su dirección fija. "
            "El problema está en este equipo, no en la caja principal."
        )
    _logger.warning("Diagnóstico de red: %s Direcciones de este equipo: %s", motivo, locales)
    return motivo
