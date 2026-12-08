import os
import time
import asyncio
import logging

from .config import Settings, BYPASS_HEADER
from urllib.parse import urljoin

from .fetch import FetchResult, REDIRECT_CODES
from .urls import check_outbound, BlockedURL

logger = logging.getLogger("crawler.render")
_BLOCKED_TYPES = {"image", "media", "font"}


def playwright_available() -> bool:
    try:
        import playwright.async_api  # noqa: F401
        return True
    except ImportError:
        return False


class Renderer:
    """Headless Chromium. Every request (including each redirect hop, which is returned to the
    browser unfollowed) passes the outbound check; the bypass header is added only for the
    configured HTTPS origin and removed everywhere else. WebSockets are refused."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._pw = None
        self._browser = None
        self._lock = asyncio.Lock()
        self.available = False
        self.problem = "not checked yet"

    async def probe(self) -> None:
        """Check that the Chromium binary exists, without launching it."""
        if not playwright_available():
            self.available, self.problem = False, "Playwright is not installed (pip install playwright)"
            return
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                path = pw.chromium.executable_path
            self.available = bool(path) and os.path.exists(path)
            self.problem = "" if self.available else "Chromium is missing (python -m playwright install chromium)"
        except Exception as e:
            self.available, self.problem = False, f"Playwright failed to start: {type(e).__name__}"

    async def _ensure(self):
        async with self._lock:
            if self._browser is None:
                from playwright.async_api import async_playwright
                self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(headless=True)
        return self._browser

    async def close(self):
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
        self._browser = self._pw = None

    async def render(self, url: str, scope=None) -> FetchResult:
        started = time.monotonic()
        result = FetchResult(url=url, final_url=url, rendered=True)
        try:
            await check_outbound(url, self.settings)
            browser = await self._ensure()
        except BlockedURL as e:
            result.error = f"blocked: {e}"
            return result
        except Exception as e:
            result.error = f"JavaScript rendering unavailable: {type(e).__name__}: {e}"
            return result
        context = await browser.new_context(user_agent=self.settings.user_agent, service_workers="block")
        blocked: list[str] = []

        async def handle(route, request):
            if request.resource_type in _BLOCKED_TYPES:
                return await route.abort()
            # Chromium follows a fulfilled redirect without calling the route again, so hops are followed here.
            is_main = request.is_navigation_request() and request.frame == page.main_frame
            base_headers = {k: v for k, v in request.headers.items() if k.lower() != BYPASS_HEADER}
            current = request.url
            try:
                for _hop in range(self.settings.max_redirects + 1):
                    if is_main and scope and current != url and (reason := scope(current)):
                        blocked.append(f"skip:{reason}")
                        return await route.abort("blockedbyclient")
                    await check_outbound(current, self.settings)
                    headers = dict(base_headers)
                    if self.settings.bypass_applies(current):
                        headers[BYPASS_HEADER] = self.settings.bypass_secret
                        result.used_bypass = True
                    response = await route.fetch(url=current, headers=headers, max_redirects=0)
                    location = response.headers.get("location")
                    if response.status in REDIRECT_CODES and location:
                        current = urljoin(current, location)
                        if is_main:
                            result.redirects += 1
                        continue
                    if is_main:
                        result.final_url = current
                    return await route.fulfill(response=response)
                blocked.append(f"more than {self.settings.max_redirects} redirects")
                await route.abort()
            except BlockedURL as e:
                blocked.append(f"blocked: {e}")
                await route.abort("blockedbyclient")
            except Exception:
                await route.abort()

        try:
            await context.route("**/*", handle)
            await context.route_web_socket("**/*", lambda ws: ws.close())
            page = await context.new_page()
            response = None
            try:
                response = await page.goto(url, wait_until="networkidle", timeout=self.settings.request_timeout * 1000)
            except Exception as e:
                if not blocked:
                    result.error = f"{type(e).__name__}: {str(e).splitlines()[0]}"
            if response is None and blocked:
                first = blocked[0]
                result.error = ""
                if first.startswith("skip:"):
                    result.skip = first[5:]
                else:
                    result.error = first
            if response is not None:
                result.status = response.status
                result.content_type = (response.headers.get("content-type") or "").lower()
                if result.is_html:
                    result.html = await page.content()
        except Exception as e:
            result.error = f"{type(e).__name__}: {e}"
        finally:
            await context.close()
            result.elapsed_ms = int((time.monotonic() - started) * 1000)
            result.error = self.settings.redact(result.error)
        return result
