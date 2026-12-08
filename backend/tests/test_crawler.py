"""End-to-end crawler tests against the controlled test site (tools/test_site.py), started in-process.

Run from backend/:  python -m pytest tests -q
"""
import asyncio
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from crawler.config import Settings, BYPASS_HEADER
from crawler.engine import CrawlManager, CrawlOptions
from crawler.export import build_export
from crawler.fetch import Fetcher
from crawler.render import Renderer, playwright_available
from crawler.store import Store
from crawler.bridgebot import BridgeBotClient, BridgeBotError
from tools import test_site, stub_bridgebot

SECRET = "unit-secret-XYZ-987"


def _serve(app) -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        try:
            httpx.get(f"http://127.0.0.1:{port}/docs" if app is not test_site.app else f"http://127.0.0.1:{port}/")
            return port
        except httpx.HTTPError:
            time.sleep(0.05)
    raise RuntimeError("server did not start")


@pytest.fixture(scope="session")
def site():
    port = _serve(test_site.app)
    return f"http://127.0.0.1:{port}"


@pytest.fixture(scope="session")
def stub_url():
    return f"http://127.0.0.1:{_serve(stub_bridgebot.app)}"


def make_settings(tmp_path: Path, site: str, **kw) -> Settings:
    netloc = site.split("//")[1]
    return Settings(data_dir=tmp_path, allowed_private_hosts={netloc}, **kw)


async def crawl(tmp_path, site, cancel_after=None, **opts):
    settings = make_settings(tmp_path, site, bypass_secret=SECRET, bypass_origin="https://protected.example")
    store = Store(tmp_path / "t.sqlite3")
    fetcher, renderer = Fetcher(settings), Renderer(settings)
    manager = CrawlManager(store, settings, fetcher, renderer)
    run_id = manager.start(CrawlOptions(start_url=site + "/", **opts))
    if cancel_after is not None:
        await asyncio.sleep(cancel_after)
        manager.cancel(run_id)
    while run_id in manager.tasks:
        await asyncio.sleep(0.05)
    await fetcher.close()
    await renderer.close()
    pages = {p["url"].replace(site, ""): p for p in store.list_pages(run_id)}
    return store.get_run(run_id), pages, store


def fetched(pages):
    return {u for u, p in pages.items() if p["status"] in ("ok", "duplicate", "failed") and p["http_status"]}


@pytest.mark.asyncio
async def test_level_1_fetches_start_page_only(tmp_path, site):
    run, pages, _ = await crawl(tmp_path, site, level=1)
    assert run["status"] == "completed"
    assert fetched(pages) == {"/"}
    assert pages["/docs/"]["status"] == "skipped" and pages["/docs/"]["reason"] == "beyond level 1"


@pytest.mark.asyncio
async def test_levels_2_3_4_follow_one_two_three_hops(tmp_path, site):
    _, p2, _ = await crawl(tmp_path / "2", site, level=2)
    assert {"/", "/docs/", "/about", "/blog/post-1", "/loop-a"} <= fetched(p2)
    assert "/docs/a" in p2 and p2["/docs/a"]["depth"] == 1
    assert "/loop-b" not in fetched(p2)
    _, p3, _ = await crawl(tmp_path / "3", site, level=3)
    assert {"/docs/b", "/loop-b", "/blog/post-2"} <= fetched(p3)
    assert "/docs/deep-1" in fetched(p3)
    assert "/docs/deep-2" not in fetched(p3) and p3["/docs/deep-2"]["reason"] == "beyond level 3"
    _, p4, _ = await crawl(tmp_path / "4", site, level=4)
    assert "/docs/deep-2" in fetched(p4) and p4["/docs/deep-2"]["depth"] == 3
    assert p4["/docs/deep-3"]["status"] == "skipped" and p4["/docs/deep-3"]["depth"] == 4


@pytest.mark.asyncio
async def test_duplicates_loops_redirects_and_skips(tmp_path, site):
    run, pages, _ = await crawl(tmp_path, site, level=3)
    urls = list(pages)
    assert len(urls) == len(set(urls))
    assert not any("#" in u or "utm_source" in u or "ref=" in u for u in urls)
    assert pages["/go-docs"]["status"] == "duplicate" and "already crawled" in pages["/go-docs"]["reason"]
    assert pages["/alias"]["status"] == "duplicate" and "same content" in pages["/alias"]["reason"]
    assert pages["/missing"]["status"] == "failed" and pages["/missing"]["reason"] == "HTTP 404"
    assert pages["/file.pdf"]["status"] == "skipped" and ".pdf" in pages["/file.pdf"]["reason"]
    assert pages["/api-data"]["status"] == "skipped" and "not HTML" in pages["/api-data"]["reason"]
    assert pages["/to-external"]["status"] == "skipped" and "another host" in pages["/to-external"]["reason"]
    assert pages["/to-metadata"]["status"] in ("failed", "skipped")
    assert "non-public" in pages["/to-metadata"]["reason"] or "another host" in pages["/to-metadata"]["reason"]
    ext = [p for p in pages.values() if "example.com" in p["url"]]
    assert ext and ext[0]["reason"].startswith("different host")
    assert pages["/protected"]["status"] == "failed" and pages["/protected"]["reason"] == "HTTP 401"


@pytest.mark.asyncio
async def test_path_restriction(tmp_path, site):
    _, pages, _ = await crawl(tmp_path, site, level=4, path_prefix="/docs/")
    assert fetched(pages) >= {"/", "/docs/", "/docs/a", "/docs/b", "/docs/deep-1"}
    assert pages["/about"]["reason"] == "outside path /docs/"
    assert all(u == "/" or u.startswith("/docs/") for u in fetched(pages))


@pytest.mark.asyncio
async def test_page_limit(tmp_path, site):
    _, pages, _ = await crawl(tmp_path, site, level=4, page_limit=5)
    attempted = [p for p in pages.values() if p["fetched_at"]]
    assert len(attempted) == 5
    assert any(p["reason"] == "page limit reached (5)" for p in pages.values())


@pytest.mark.asyncio
async def test_cancellation(tmp_path, site):
    run, pages, _ = await crawl(tmp_path, site, level=4, render_js=playwright_available(), cancel_after=0.3)
    assert run["status"] == "cancelled"
    assert not any(p["status"] in ("queued", "fetching") for p in pages.values())


@pytest.mark.skipif(not playwright_available(), reason="playwright not installed")
@pytest.mark.asyncio
async def test_js_rendering(tmp_path, site):
    _, static, _ = await crawl(tmp_path / "s", site, level=2)
    assert static["/js-page"]["eligible"] == 0
    run, rendered, store = await crawl(tmp_path / "r", site, level=3, render_js=True)
    assert rendered["/js-page"]["eligible"] == 1 and rendered["/js-page"]["rendered"] == 1
    assert "/js-only-link" in fetched(rendered)
    assert rendered["/go-docs"]["status"] == "duplicate"
    assert "non-public" in rendered["/to-metadata"]["reason"] or "another host" in rendered["/to-metadata"]["reason"]


@pytest.mark.asyncio
async def test_secret_not_sent_to_other_origins(tmp_path, site):
    test_site.SEEN.clear()
    await crawl(tmp_path, site, level=3)
    assert test_site.SEEN and not any(r["bypass"] for r in test_site.SEEN)


def _mock_transport(log):
    def handler(request: httpx.Request):
        log.append((str(request.url), request.headers.get(BYPASS_HEADER)))
        if request.url.path == "/go-elsewhere":
            return httpx.Response(302, headers={"location": "https://other.example/landing"})
        if request.url.path == "/go-http":
            return httpx.Response(302, headers={"location": "http://protected.example/plain"})
        if request.headers.get(BYPASS_HEADER) != SECRET and request.url.host == "protected.example":
            return httpx.Response(401, html="<title>Denied</title>")
        return httpx.Response(200, html=f"<title>OK</title><main>Echo {request.headers.get(BYPASS_HEADER)}</main>")
    return httpx.MockTransport(handler)


async def _public(_host, _port):
    return ["93.184.216.34"]


@pytest.mark.asyncio
async def test_bypass_only_to_configured_https_origin(tmp_path):
    from crawler.extract import extract
    log = []
    settings = Settings(data_dir=tmp_path, bypass_secret=SECRET, bypass_origin="https://protected.example")
    f = Fetcher(settings, transport=_mock_transport(log), resolver=_public)
    ok = await f.fetch("https://protected.example/docs")
    assert ok.status == 200 and ok.used_bypass
    assert log[-1] == ("https://protected.example/docs", SECRET)
    assert SECRET not in settings.redact(extract(ok.html, ok.final_url).text)
    await f.fetch("https://protected.example/go-elsewhere")
    assert log[-1] == ("https://other.example/landing", None)
    await f.fetch("https://protected.example/go-http")
    assert log[-1] == ("http://protected.example/plain", None)
    await f.fetch("https://protected.example:8443/x")
    assert log[-1][1] is None
    await f.fetch("https://sub.protected.example/x")
    assert log[-1][1] is None
    await f.close()


def test_bypass_origin_must_be_https(monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL_BYPASS_SECRET", SECRET)
    monkeypatch.setenv("VERCEL_BYPASS_ORIGIN", "http://protected.example")
    s = Settings.from_env()
    assert not s.bypass_configured and "https" in s.bypass_problem
    monkeypatch.setenv("VERCEL_BYPASS_ORIGIN", "https://protected.example/path")
    assert not Settings.from_env().bypass_configured


@pytest.mark.asyncio
async def test_private_addresses_blocked(tmp_path):
    f = Fetcher(Settings(data_dir=tmp_path))
    for url in ("http://127.0.0.1:8001/", "http://169.254.169.254/", "http://10.0.0.1/", "http://[::1]/",
                "file:///etc/passwd", "http://user:pw@example.com/"):
        res = await f.fetch(url)
        assert res.error.startswith("blocked"), url
    await f.close()


@pytest.mark.asyncio
async def test_export_round_trips_and_publish_via_stub(tmp_path, site, stub_url):
    run, pages, store = await crawl(tmp_path, site, level=3)
    assert pages["/docs/long"]["text_chars"] > 8000
    eligible = [p for p in store.get_pages(run["id"], [p["id"] for p in pages.values()]) if p["eligible"]]
    assert eligible
    long_page = dict(eligible[0], text=("word " * 5000 + "\n\n") * 2)
    file = build_export(run, [long_page], None, 1)
    assert file["version"] == 1 and file["sources"][0]["total_parts"] > 1
    assert "".join(r["content"] for r in file["sources"]) == long_page["text"]
    assert all(r["type"] == "url" and r["category"] == site.split("//")[1] for r in file["sources"])

    client = BridgeBotClient(make_settings(tmp_path, site))
    httpx.post(f"{stub_url}/api/_stub/reset")
    await client.connect(stub_url, "admin@example.com", "stub-password")
    diff = await client.diff("ws-test", eligible)
    assert {d["state"] for d in diff} == {"new"}
    result = await client.publish("ws-test", run, eligible, "Docs", 0)
    assert result["imported"] == len(eligible) and not result["not_applied"]
    assert {d["state"] for d in await client.diff("ws-test", eligible)} == {"unchanged"}
    assert {d["state"] for d in await client.diff("ws-other", eligible)} == {"new"}

    # Edits made inside BridgeBot (category/priority/active) survive a refresh of changed content.
    target = (await client.diff("ws-test", eligible))[0]
    sid = target["source"]["id"]
    httpx.patch(f"{stub_url}/api/_stub/sources/{sid}",
                json={"category": "Kept", "priority": 2, "is_active": False, "content": "old text"})
    assert (await client.diff("ws-test", eligible))[0]["state"] == "changed"
    result = await client.publish("ws-test", run, eligible, "Docs", 0)
    assert result["updated"] == 1 and result["imported"] == 0 and not result["not_applied"]
    after = (await client.diff("ws-test", eligible))[0]["source"]
    assert after["id"] == sid and after["category"] == "Kept" and after["priority"] == 2 and after["is_active"] is False


@pytest.mark.asyncio
async def test_kb_browser_reads_existing_entries(tmp_path, site, stub_url):
    client = BridgeBotClient(make_settings(tmp_path, site))
    httpx.post(f"{stub_url}/api/_stub/reset")
    await client.connect(stub_url, "admin@example.com", "stub-password")
    assert (await client.kb_list("ws-test"))["entries"] == []

    token = {"Authorization": f"Bearer {stub_bridgebot.TOKEN}", "X-Instance-ID": "ws-test"}
    httpx.post(f"{stub_url}/api/knowledge/import", headers=token, json={"version": 1, "sources": [
        {"id": "faq-1", "type": "faq", "title": "Reset password", "content": "Go to settings. " * 40,
         "category": "Account", "priority": 1},
        {"id": "url-1", "type": "url", "title": "Docs home", "content": "Welcome", "url": "https://d.example/?utm_x=1"},
    ]})
    # Cached: the new entries show only after a refresh.
    assert (await client.kb_list("ws-test"))["count"] == 0
    listing = await client.kb_list("ws-test", refresh=True)
    assert listing["count"] == 2 and listing["capped"] is False
    by_title = {e["title"]: e for e in listing["entries"]}
    faq = by_title["Reset password"]
    assert faq["type"] == "faq" and faq["category"] == "Account" and faq["priority"] == 1
    assert "content" not in faq and faq["content_chars"] == len("Go to settings. " * 40)
    assert by_title["Docs home"]["canonical_url"] == "https://d.example/"
    entry = await client.kb_entry("ws-test", faq["id"])
    assert entry["content"].startswith("Go to settings.")
    assert (await client.kb_list("ws-other", refresh=True))["count"] == 0

    with pytest.raises(BridgeBotError) as missing:
        await client.kb_entry("ws-test", "no-such-id")
    assert missing.value.status == 404
    with pytest.raises(BridgeBotError) as unknown:
        await client.kb_list("not-my-workspace")
    assert unknown.value.status == 422
    client.disconnect()
    with pytest.raises(BridgeBotError) as gone:
        await client.kb_list("ws-test")
    assert gone.value.status == 409
