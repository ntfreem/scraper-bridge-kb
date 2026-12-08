import time
import logging
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx

from .config import Settings, BYPASS_HEADER
from .urls import check_outbound, BlockedURL

logger = logging.getLogger("crawler.fetch")
REDIRECT_CODES = {301, 302, 303, 307, 308}
HTML_TYPES = ("text/html", "application/xhtml+xml")


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int | None = None
    content_type: str = ""
    html: str = ""
    error: str = ""
    skip: str = ""
    used_bypass: bool = False
    redirects: int = 0
    elapsed_ms: int = 0
    rendered: bool = False

    @property
    def is_html(self) -> bool:
        return any(t in self.content_type for t in HTML_TYPES)


class Fetcher:
    """HTTP fetcher; every request and redirect hop passes the outbound check and the bypass-origin rule."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None, resolver=None):
        self.settings = settings
        self.resolver = resolver
        self.client = httpx.AsyncClient(follow_redirects=False, timeout=settings.request_timeout,
                                        transport=transport, trust_env=False)

    async def close(self):
        await self.client.aclose()

    def headers_for(self, url: str) -> dict:
        headers = {"User-Agent": self.settings.user_agent,
                   "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                   "Accept-Language": "en-US,en;q=0.9"}
        if self.settings.bypass_applies(url):
            headers[BYPASS_HEADER] = self.settings.bypass_secret
        return headers

    async def fetch(self, url: str, scope=None) -> FetchResult:
        """scope(url) -> reason string to stop before requesting a redirect target, or None."""
        started = time.monotonic()
        result = FetchResult(url=url, final_url=url)
        current = url
        try:
            for hop in range(self.settings.max_redirects + 1):
                if hop and scope and (reason := scope(current)):
                    result.final_url, result.skip = current, reason
                    return result
                await check_outbound(current, self.settings, self.resolver)
                headers = self.headers_for(current)
                result.used_bypass |= BYPASS_HEADER in headers
                async with self.client.stream("GET", current, headers=headers) as resp:
                    result.status = resp.status_code
                    result.final_url = current
                    location = resp.headers.get("location")
                    if resp.status_code in REDIRECT_CODES and location:
                        current = urljoin(current, location)
                        result.redirects += 1
                        continue
                    result.content_type = resp.headers.get("content-type", "").lower()
                    if result.is_html:
                        body = bytearray()
                        async for chunk in resp.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > self.settings.max_page_bytes:
                                result.error = f"page larger than {self.settings.max_page_bytes:,} bytes"
                                return result
                        result.html = body.decode(resp.encoding or "utf-8", errors="replace")
                    return result
            result.error = f"more than {self.settings.max_redirects} redirects"
        except BlockedURL as e:
            result.final_url, result.error = current, f"blocked: {e}"
        except httpx.TimeoutException:
            result.error = "timed out"
        except httpx.HTTPError as e:
            result.error = f"{type(e).__name__}: {e}"
        finally:
            result.elapsed_ms = int((time.monotonic() - started) * 1000)
            result.error = self.settings.redact(result.error)
        return result
