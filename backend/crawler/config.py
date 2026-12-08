import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

BACKEND_DIR = Path(__file__).resolve().parent.parent
BYPASS_HEADER = "x-vercel-protection-bypass"


def _bool(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def origin_of(url: str) -> str:
    """scheme://host[:port], lower-cased, default ports dropped."""
    p = urlsplit(url.strip())
    if not p.scheme or not p.hostname:
        return ""
    scheme = p.scheme.lower()
    port = p.port
    host = p.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if port is None or (scheme, port) in (("http", 80), ("https", 443)):
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


@dataclass
class Settings:
    data_dir: Path
    bypass_secret: str = ""
    bypass_origin: str = ""
    bypass_problem: str = ""
    allowed_private_hosts: set = field(default_factory=set)
    bridgebot_allow_http: bool = False
    user_agent: str = "BridgeBotKnowledgeCrawler/1.0 (+internal)"
    concurrency: int = 4
    request_timeout: float = 20.0
    max_page_bytes: int = 5_000_000
    max_redirects: int = 5
    frontend_build_dir: Path = BACKEND_DIR.parent / "frontend" / "build"

    @property
    def bypass_configured(self) -> bool:
        return bool(self.bypass_secret and self.bypass_origin)

    def bypass_applies(self, url: str) -> bool:
        """The secret is sent only to the exact configured HTTPS origin."""
        return self.bypass_configured and url.lower().startswith("https://") and origin_of(url) == self.bypass_origin

    def redact(self, text: str) -> str:
        if self.bypass_secret and text:
            return text.replace(self.bypass_secret, "[redacted]")
        return text

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(os.environ.get("CRAWLER_DATA_DIR") or BACKEND_DIR / "data")
        secret = os.environ.get("VERCEL_BYPASS_SECRET", "").strip()
        raw_origin = os.environ.get("VERCEL_BYPASS_ORIGIN", "").strip()
        origin, problem = "", ""
        if secret or raw_origin:
            candidate = origin_of(raw_origin)
            if not secret:
                problem = "VERCEL_BYPASS_ORIGIN is set but VERCEL_BYPASS_SECRET is empty"
            elif not candidate.startswith("https://"):
                problem = "VERCEL_BYPASS_ORIGIN must be an https:// origin; the secret will not be sent"
            elif urlsplit(raw_origin).path not in ("", "/"):
                problem = "VERCEL_BYPASS_ORIGIN must be an origin only (no path)"
            else:
                origin = candidate
        hosts = {h.strip().lower() for h in os.environ.get("CRAWLER_ALLOWED_PRIVATE_HOSTS", "").split(",") if h.strip()}
        s = cls(data_dir=data_dir, bypass_secret=secret, bypass_origin=origin, bypass_problem=problem,
                allowed_private_hosts=hosts, bridgebot_allow_http=_bool("BRIDGEBOT_ALLOW_HTTP"))
        if os.environ.get("CRAWLER_CONCURRENCY"):
            s.concurrency = max(1, min(16, int(os.environ["CRAWLER_CONCURRENCY"])))
        if os.environ.get("FRONTEND_BUILD_DIR"):
            s.frontend_build_dir = Path(os.environ["FRONTEND_BUILD_DIR"])
        return s
