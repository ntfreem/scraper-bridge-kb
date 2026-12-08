import hashlib
import ipaddress
import asyncio
import socket
from urllib.parse import urlsplit, urlunsplit, urljoin, urlparse, parse_qsl, urlencode

from .config import Settings

# Same list and logic as BridgeBot's _canonical_url (backend/server.py), so URLs match on publish.
_TRACKING_PREFIXES = ("utm_", "_gl", "_ga", "_gcl", "fbclid", "gclid", "mc_cid", "mc_eid", "ref")

SKIP_EXTENSIONS = {
    ".pdf", ".zip", ".gz", ".tar", ".tgz", ".rar", ".7z", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg",
    ".ico", ".bmp", ".mp4", ".mp3", ".wav", ".mov", ".avi", ".webm", ".woff", ".woff2", ".ttf", ".otf",
    ".css", ".js", ".json", ".xml", ".rss", ".csv", ".xls", ".xlsx", ".doc", ".docx", ".ppt", ".pptx",
    ".exe", ".dmg", ".apk", ".iso", ".txt", ".map",
}


def bridgebot_canonical(raw: str) -> str:
    parsed = urlparse(raw)
    kept = [(k, v) for k, v in parse_qsl(parsed.query)
            if not any(k.lower().startswith(p) for p in _TRACKING_PREFIXES)]
    return parsed._replace(query=urlencode(kept) if kept else "", fragment="").geturl()


def normalize(url: str, base: str | None = None) -> str | None:
    """Absolute http(s) URL without fragment or tracking params; scheme/host lower-cased."""
    try:
        absolute = urljoin(base, url.strip()) if base else url.strip()
        p = urlsplit(absolute)
    except ValueError:
        return None
    scheme = p.scheme.lower()
    if scheme not in ("http", "https") or not p.hostname:
        return None
    try:
        port = p.port
    except ValueError:
        return None
    host = p.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    netloc = host if port is None or (scheme, port) in (("http", 80), ("https", 443)) else f"{host}:{port}"
    cleaned = urlunsplit((scheme, netloc, p.path or "/", p.query, ""))
    return bridgebot_canonical(cleaned)


def netloc_of(url: str) -> str:
    return urlsplit(url).netloc.lower()


def path_of(url: str) -> str:
    return urlsplit(url).path or "/"


def extension_of(url: str) -> str:
    last = path_of(url).rsplit("/", 1)[-1]
    return ("." + last.rsplit(".", 1)[-1].lower()) if "." in last else ""


def group_id_for(canonical_url: str) -> str:
    return "bbcrawler:" + hashlib.sha256(canonical_url.encode()).hexdigest()[:32]


class BlockedURL(Exception):
    pass


async def _default_resolver(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


async def check_outbound(url: str, settings: Settings, resolver=None) -> None:
    """Raise BlockedURL unless url is http(s) to a public address (or an explicitly allowed host:port)."""
    p = urlsplit(url)
    if p.scheme.lower() not in ("http", "https"):
        raise BlockedURL(f"scheme '{p.scheme}' is not allowed")
    if p.username or p.password:
        raise BlockedURL("credentials in the URL are not allowed")
    host = (p.hostname or "").lower()
    if not host:
        raise BlockedURL("URL has no host")
    port = p.port or (443 if p.scheme.lower() == "https" else 80)
    if f"{host}:{port}" in settings.allowed_private_hosts:
        return
    try:
        addresses = await (resolver or _default_resolver)(host, port)
    except (OSError, UnicodeError) as e:
        raise BlockedURL(f"could not resolve {host}: {e}")
    if not addresses:
        raise BlockedURL(f"could not resolve {host}")
    for addr in addresses:
        ip = ipaddress.ip_address(addr.split("%", 1)[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            raise BlockedURL(f"{host} resolves to a non-public address ({ip}); "
                             "add it to CRAWLER_ALLOWED_PRIVATE_HOSTS to allow it")
