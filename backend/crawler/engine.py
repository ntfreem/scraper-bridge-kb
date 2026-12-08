import asyncio
import hashlib
import logging
from dataclasses import dataclass, asdict

from .config import Settings
from .extract import extract
from .fetch import Fetcher, FetchResult
from .render import Renderer
from .store import Store, now_iso
from .urls import normalize, netloc_of, path_of, extension_of, SKIP_EXTENSIONS

logger = logging.getLogger("crawler.engine")
MIN_TEXT_CHARS = 50
MAX_RECORDED_URLS = 5000


@dataclass
class CrawlOptions:
    start_url: str
    level: int = 1
    path_prefix: str = ""
    page_limit: int = 50
    render_js: bool = False
    category: str = ""


def normalize_prefix(prefix: str) -> str:
    prefix = (prefix or "").strip()
    if not prefix or prefix == "/":
        return ""
    return prefix if prefix.startswith("/") else "/" + prefix


class CrawlManager:
    def __init__(self, store: Store, settings: Settings, fetcher: Fetcher, renderer: Renderer):
        self.store, self.settings, self.fetcher, self.renderer = store, settings, fetcher, renderer
        self.tasks: dict[str, asyncio.Task] = {}

    async def fetch_one(self, url: str, render_js: bool, scope=None) -> FetchResult:
        if render_js:
            return await self.renderer.render(url, scope)
        return await self.fetcher.fetch(url, scope)

    def start(self, opts: CrawlOptions) -> str:
        run_id = self.store.create_run(opts.start_url, asdict(opts))
        task = asyncio.create_task(self._run(run_id, opts))
        self.tasks[run_id] = task
        task.add_done_callback(lambda _t: self.tasks.pop(run_id, None))
        return run_id

    def cancel(self, run_id: str) -> bool:
        task = self.tasks.get(run_id)
        if not task:
            return False
        task.cancel()
        return True

    async def shutdown(self):
        for task in list(self.tasks.values()):
            task.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    async def _run(self, run_id: str, opts: CrawlOptions):
        crawl = _Crawl(self, run_id, opts)
        try:
            await crawl.execute()
            self.store.finish_run(run_id, "completed")
        except asyncio.CancelledError:
            self.store.finish_run(run_id, "cancelled")
        except Exception as e:
            logger.exception("run %s failed", run_id)
            self.store.finish_run(run_id, "failed", self.settings.redact(f"{type(e).__name__}: {e}"))


class _Crawl:
    def __init__(self, manager: CrawlManager, run_id: str, opts: CrawlOptions):
        self.m, self.run_id, self.opts = manager, run_id, opts
        self.store = manager.store
        self.start = normalize(opts.start_url)
        self.netloc = netloc_of(self.start)
        self.prefix = normalize_prefix(opts.path_prefix)
        self.max_depth = opts.level - 1
        self.seen: set[str] = set()
        self.claimed: set[str] = set()
        self.hashes: dict[str, tuple] = {}
        self.order: dict[str, int] = {}
        self.enqueued = 0
        self.queue: asyncio.Queue = asyncio.Queue()

    def skip_reason(self, url: str, depth: int) -> str:
        if netloc_of(url) != self.netloc:
            return f"different host ({netloc_of(url)})"
        if self.prefix and not path_of(url).startswith(self.prefix):
            return f"outside path {self.prefix}"
        ext = extension_of(url)
        if ext in SKIP_EXTENSIONS:
            return f"not a web page ({ext} file)"
        if depth > self.max_depth:
            return f"beyond level {self.opts.level}"
        return ""

    def scope(self, url: str) -> str | None:
        target = normalize(url) or url
        if netloc_of(target) != self.netloc:
            return f"redirects to another host ({netloc_of(target)})"
        return None

    async def execute(self):
        self.seen.add(self.start)
        self.claimed.add(self.start)
        self.enqueued = 1
        page_id = self.store.add_page(self.run_id, self.start, 0, None, "queued")
        self.order[page_id] = 0
        await self.queue.put((page_id, self.start, 0))
        workers = [asyncio.create_task(self.worker()) for _ in range(self.m.settings.concurrency)]
        try:
            await self.queue.join()
        finally:
            for w in workers:
                w.cancel()
            await asyncio.gather(*workers, return_exceptions=True)

    def discover(self, url: str, depth: int, parent: str):
        if url in self.seen:
            return
        if len(self.seen) >= MAX_RECORDED_URLS:
            return
        self.seen.add(url)
        reason = self.skip_reason(url, depth)
        if not reason and self.enqueued >= self.opts.page_limit:
            reason = f"page limit reached ({self.opts.page_limit})"
        if reason:
            self.store.add_page(self.run_id, url, depth, parent, "skipped", reason)
            return
        self.enqueued += 1
        self.claimed.add(url)
        page_id = self.store.add_page(self.run_id, url, depth, parent, "queued")
        self.order[page_id] = len(self.order)
        self.queue.put_nowait((page_id, url, depth))

    async def worker(self):
        while True:
            page_id, url, depth = await self.queue.get()
            try:
                await self.process(page_id, url, depth)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning("page failed: %s (%s)", url, type(e).__name__)
                self.store.update_page(page_id, status="failed",
                                       reason=self.m.settings.redact(f"{type(e).__name__}: {e}"))
            finally:
                self.queue.task_done()

    async def process(self, page_id: str, url: str, depth: int):
        redact = self.m.settings.redact
        self.store.update_page(page_id, status="fetching")
        res = await self.m.fetch_one(url, self.opts.render_js, self.scope)
        final = normalize(res.final_url) or url
        base = dict(http_status=res.status, final_url=final, content_type=res.content_type[:120],
                    rendered=int(res.rendered), elapsed_ms=res.elapsed_ms, fetched_at=now_iso())
        if res.skip:
            return self.store.update_page(page_id, status="skipped", reason=res.skip, **base)
        if res.error:
            return self.store.update_page(page_id, status="failed", reason=res.error, **base)
        if final != url:
            if final in self.claimed:
                return self.store.update_page(page_id, status="duplicate",
                                              reason=f"redirects to {final} (already crawled)", **base)
            if self.prefix and not path_of(final).startswith(self.prefix):
                return self.store.update_page(page_id, status="skipped",
                                              reason=f"redirects outside path {self.prefix}", **base)
            self.claimed.add(final)
            self.seen.add(final)
        if res.status is not None and res.status >= 400:
            return self.store.update_page(page_id, status="failed", reason=f"HTTP {res.status}", **base)
        if not res.is_html:
            return self.store.update_page(page_id, status="skipped",
                                          reason=f"not HTML ({res.content_type or 'no content type'})", **base)
        ex = extract(res.html, res.final_url)
        title, text = redact(ex.title), redact(ex.text)
        digest = hashlib.sha256(f"{title}\x00{text}".encode()).hexdigest()
        order = self.order[page_id]
        if digest in self.hashes:
            first_order, first_id, first_url = self.hashes[digest]
            if first_order < order:
                return self.store.update_page(page_id, status="duplicate", title=title, text_chars=len(text),
                                              content_hash=digest, reason=f"same content as {first_url}", **base)
            # Discovery order decides which copy is kept, not which fetch finished first.
            self.store.update_page(first_id, status="duplicate", text="", eligible=0,
                                   reason=f"same content as {final}")
        self.hashes[digest] = (order, page_id, final)
        eligible = len(text) >= MIN_TEXT_CHARS
        self.store.update_page(page_id, status="ok", title=title, text=text, text_chars=len(text),
                               content_hash=digest, eligible=int(eligible),
                               reason="" if eligible else f"too little text ({len(text)} chars)", **base)
        for link_base, href in ex.links:
            link = normalize(href, link_base)
            if link:
                self.discover(link, depth + 1, final)
