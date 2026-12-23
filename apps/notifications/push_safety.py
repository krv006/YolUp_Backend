"""Web push manzili brauzerdan keladi, lekin so'rovni SERVER yuboradi: u orqali ichki tarmoqqa yo'l ochilmasin (SSRF).

Ruxsat: faqat HTTPS va ochiq (global) manzil. Xizmatlar ro'yxati bilan cheklanmaydi — yangi brauzer xizmati ham ishlayveradi.
"""
import ipaddress
import socket
from urllib.parse import urlsplit

import requests

PRIVATE_SUFFIXES = ('.localhost', '.local', '.internal', '.lan', '.home.arpa')


def _public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split('%')[0])
    return ip.is_global and not ip.is_multicast


def _literal_ip(host: str):
    """Host IP yozuvi bo'lsa (shu jumladan `127.1`, `0x7f.0.0.1` kabi shakllar) — manzilning o'zi, aks holda None."""
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    try:
        return socket.inet_ntoa(socket.inet_aton(host))
    except (OSError, ValueError):
        return None


def is_public_endpoint(url: str, *, resolve: bool = False) -> bool:
    """`resolve=True` — yuborishdan oldin: nom ichki manzilga ko'rsatmasligi ham tekshiriladi."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or '').rstrip('.').lower()
        port = parts.port or 443
    except ValueError:
        return False
    if parts.scheme != 'https' or not host:
        return False
    literal = _literal_ip(host)
    if literal is not None:
        return _public_ip(literal)
    if '.' not in host or host.endswith(PRIVATE_SUFFIXES):  # `redis`, `db.internal`: faqat ichki tarmoqda ma'noli nom
        return False
    if not resolve:
        return True
    try:
        found = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return True  # nom topilmadi: so'rov baribir hech qayerga bormaydi, xatoni yuborishning o'zi beradi
    return all(_public_ip(str(item[4][0])) for item in found)


class NoRedirectSession(requests.Session):
    """Push serveri 30x javobi bilan so'rovni ichki manzilga burib yubora olmasin."""

    def request(self, method, url, *args, **kwargs):
        kwargs['allow_redirects'] = False
        return super().request(method, url, *args, **kwargs)
