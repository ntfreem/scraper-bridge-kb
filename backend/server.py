import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from fastapi import FastAPI, APIRouter, HTTPException  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402
import os  # noqa: E402

from crawler.config import Settings  # noqa: E402
from crawler.store import Store  # noqa: E402
from crawler.fetch import Fetcher  # noqa: E402
from crawler.render import Renderer  # noqa: E402
from crawler.engine import CrawlManager, CrawlOptions, MIN_TEXT_CHARS  # noqa: E402
from crawler.extract import extract, chunk_text  # noqa: E402
from crawler.export import build_export, default_category  # noqa: E402
from crawler.bridgebot import BridgeBotClient, BridgeBotError  # noqa: E402
from crawler.urls import normalize  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("crawler")

settings = Settings.from_env()
store = Store(settings.data_dir / "crawler.sqlite3")
fetcher = Fetcher(settings)
renderer = Renderer(settings)
manager = CrawlManager(store, settings, fetcher, renderer)
bridgebot = BridgeBotClient(settings)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    recovered = store.recover_interrupted()
    await renderer.probe()
    if not renderer.available:
        logger.info("JavaScript rendering unavailable: %s", renderer.problem)
    if recovered:
        logger.info("Marked %d interrupted run(s)", recovered)
    if settings.bypass_problem:
        logger.warning("Vercel bypass disabled: %s", settings.bypass_problem)
    yield
    await manager.shutdown()
    await fetcher.close()
    await renderer.close()


app = FastAPI(title="BridgeBot Knowledge Crawler", lifespan=lifespan)
api = APIRouter(prefix="/api")


class TestAccessBody(BaseModel):
    url: str
    render_js: bool = False


class CrawlBody(BaseModel):
    start_url: str
    level: int = Field(1, ge=1, le=4)
    path_prefix: str = ""
    page_limit: int = Field(50, ge=1, le=2000)
    render_js: bool = False
    category: str = Field("", max_length=80)


class SelectionBody(BaseModel):
    page_ids: list[str] = []
    category: str | None = Field(None, max_length=80)
    priority: int = Field(0, ge=0, le=2)


class ConnectBody(BaseModel):
    base_url: str
    email: str
    password: str


class DiffBody(BaseModel):
    instance_id: str
    page_ids: list[str]


class PublishBody(DiffBody):
    category: str | None = Field(None, max_length=80)
    priority: int = Field(0, ge=0, le=2)


def _start_url(raw: str) -> str:
    url = normalize(raw if "://" in raw else f"https://{raw}")
    if not url:
        raise HTTPException(422, "Enter an http(s) URL")
    return url


def _run_or_404(run_id: str) -> dict:
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


def _selected(run_id: str, page_ids: list[str]) -> list[dict]:
    if not page_ids:
        raise HTTPException(422, "Select at least one page")
    pages = [p for p in store.get_pages(run_id, page_ids) if p["eligible"]]
    if not pages:
        raise HTTPException(422, "None of the selected pages are eligible")
    return pages


@api.get("/health")
async def health():
    return {"ok": True}


@api.get("/settings")
async def get_settings():
    return {
        "js_rendering_available": renderer.available,
        "js_rendering_problem": renderer.problem,
        "bypass": {"configured": settings.bypass_configured, "origin": settings.bypass_origin,
                   "problem": settings.bypass_problem},
        "allowed_private_hosts": sorted(settings.allowed_private_hosts),
        "concurrency": settings.concurrency,
        "min_text_chars": MIN_TEXT_CHARS,
    }


@api.post("/test-access")
async def test_access(body: TestAccessBody):
    url = _start_url(body.url)
    res = await manager.fetch_one(url, body.render_js)
    out = {"url": url, "final_url": res.final_url, "status": res.status, "content_type": res.content_type,
           "redirects": res.redirects, "elapsed_ms": res.elapsed_ms, "rendered": res.rendered,
           "used_bypass": res.used_bypass, "error": res.error or res.skip, "title": "", "text_preview": "",
           "text_chars": 0, "links": 0}
    if res.html and not res.error:
        ex = extract(res.html, res.final_url)
        text = settings.redact(ex.text)
        out.update(title=settings.redact(ex.title), text_preview=text[:1500], text_chars=len(text), links=len(ex.links))
        if res.status and res.status < 400 and len(text) < MIN_TEXT_CHARS:
            out["error"] = f"very little text extracted ({len(text)} chars); try JavaScript rendering"
    elif not res.error and res.status and not res.is_html:
        out["error"] = f"not an HTML page ({res.content_type or 'no content type'})"
    return out


@api.post("/runs")
async def create_run(body: CrawlBody):
    if body.render_js and not renderer.available:
        raise HTTPException(422, f"JavaScript rendering unavailable: {renderer.problem}")
    opts = CrawlOptions(start_url=_start_url(body.start_url), level=body.level, path_prefix=body.path_prefix.strip(),
                        page_limit=body.page_limit, render_js=body.render_js, category=body.category.strip())
    return store.get_run(manager.start(opts))


@api.get("/runs")
async def list_runs():
    return store.list_runs()


@api.get("/runs/{run_id}")
async def get_run(run_id: str):
    run = _run_or_404(run_id)
    run["in_flight"] = store.in_flight(run_id) if run["status"] == "running" else []
    run["default_category"] = default_category(run)
    return run


@api.get("/runs/{run_id}/pages")
async def list_pages(run_id: str):
    _run_or_404(run_id)
    return store.list_pages(run_id)


@api.get("/runs/{run_id}/pages/{page_id}")
async def get_page(run_id: str, page_id: str):
    page = store.get_page(run_id, page_id)
    if not page:
        raise HTTPException(404, "Page not found")
    page["chunks"] = chunk_text(page["text"]) if page["text"] else []
    return page


@api.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str):
    run = _run_or_404(run_id)
    if run["status"] != "running" or not manager.cancel(run_id):
        raise HTTPException(409, "Run is not running")
    return {"cancelling": True}


@api.delete("/runs/{run_id}")
async def delete_run(run_id: str):
    _run_or_404(run_id)
    if run_id in manager.tasks:
        raise HTTPException(409, "Cancel the run before deleting it")
    store.delete_run(run_id)
    return {"deleted": True}


@api.post("/runs/{run_id}/export")
async def export_run(run_id: str, body: SelectionBody):
    run = _run_or_404(run_id)
    payload = build_export(run, _selected(run_id, body.page_ids), body.category, body.priority)
    name = f"bridgebot-crawl-{run['start_url'].split('/')[2].replace(':', '_')}-{run_id[:8]}.json"
    return JSONResponse(payload, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@api.get("/bridgebot/status")
async def bridgebot_status():
    return bridgebot.status()


@api.post("/bridgebot/connect")
async def bridgebot_connect(body: ConnectBody):
    return await bridgebot.connect(body.base_url, body.email, body.password)


@api.post("/bridgebot/disconnect")
async def bridgebot_disconnect():
    bridgebot.disconnect()
    return bridgebot.status()


@api.post("/runs/{run_id}/bridgebot/diff")
async def bridgebot_diff(run_id: str, body: DiffBody):
    _run_or_404(run_id)
    return await bridgebot.diff(body.instance_id, _selected(run_id, body.page_ids))


@api.post("/runs/{run_id}/bridgebot/publish")
async def bridgebot_publish(run_id: str, body: PublishBody):
    run = _run_or_404(run_id)
    return await bridgebot.publish(body.instance_id, run, _selected(run_id, body.page_ids), body.category, body.priority)


@api.get("/bridgebot/kb")
async def bridgebot_kb(instance_id: str, refresh: bool = False):
    """Read-only listing of a workspace's knowledge entries (without full text)."""
    return await bridgebot.kb_list(instance_id, refresh)


@api.get("/bridgebot/kb/{source_id}")
async def bridgebot_kb_entry(source_id: str, instance_id: str):
    entry = await bridgebot.kb_entry(instance_id, source_id)
    entry["chunks"] = chunk_text(entry["content"]) if entry["content"] else []
    return entry


@app.exception_handler(BridgeBotError)
async def bridgebot_error(_request, exc: BridgeBotError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,
    allow_origins=[o for o in os.environ.get("CORS_ORIGINS", "").split(",") if o] or [],
    allow_methods=["*"],
    allow_headers=["*"],
)

if settings.frontend_build_dir.is_dir():
    build_dir = settings.frontend_build_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        candidate = (build_dir / path).resolve()
        if path and candidate.is_file() and build_dir in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(build_dir / "index.html")
