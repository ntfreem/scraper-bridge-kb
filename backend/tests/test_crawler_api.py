# API regression tests for BridgeBot Knowledge Crawler (public URL), using the controlled test site
# (127.0.0.1:8766, reachable from backend) and the BridgeBot STUB (127.0.0.1:8765, reachable from here).
import glob
import os
import time

import pytest
import requests

def _base():
    url = os.environ.get("REACT_APP_BACKEND_URL")
    if not url:
        for line in open("/app/frontend/.env"):
            if line.startswith("REACT_APP_BACKEND_URL="):
                url = line.split("=", 1)[1].strip()
    return url.rstrip("/")


BASE_URL = _base()
API = f"{BASE_URL}/api"
SITE = "http://127.0.0.1:8766"
STUB = "http://127.0.0.1:8765"
SECRET = "test-bypass-secret-123"
CREATED_RUNS: list[str] = []


def _p(url):
    return url.replace(SITE, "")


def crawl(timeout=60, **body):
    body.setdefault("start_url", SITE + "/")
    r = requests.post(f"{API}/runs", json=body, timeout=30)
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    CREATED_RUNS.append(rid)
    end = time.time() + timeout
    run = r.json()
    while run["status"] == "running" and time.time() < end:
        time.sleep(0.4)
        run = requests.get(f"{API}/runs/{rid}").json()
    pages = requests.get(f"{API}/runs/{rid}/pages").json()
    return run, {_p(p["url"]): p for p in pages}, pages


@pytest.fixture(scope="session", autouse=True)
def cleanup():
    yield
    requests.post(f"{API}/bridgebot/disconnect")
    for rid in CREATED_RUNS:
        requests.delete(f"{API}/runs/{rid}")


# --- settings / secrets ---
def test_settings_hides_secret():
    r = requests.get(f"{API}/settings")
    assert r.status_code == 200
    d = r.json()
    assert d["bypass"]["configured"] is True
    assert d["bypass"]["origin"] == "https://crawler-protected-demo.vercel.app"
    assert SECRET not in r.text


# --- test access + SSRF ---
def test_test_access_ok():
    d = requests.post(f"{API}/test-access", json={"url": SITE + "/"}).json()
    assert d["status"] == 200 and d["title"] == "Home" and d["text_preview"] and not d["error"]


@pytest.mark.parametrize("url", ["http://127.0.0.1:8001/", "http://169.254.169.254/", "http://localhost:8765/"])
def test_test_access_blocked(url):
    d = requests.post(f"{API}/test-access", json={"url": url}).json()
    assert d["status"] is None and d["error"].startswith("blocked")


def test_invalid_level_rejected():
    assert requests.post(f"{API}/runs", json={"start_url": SITE + "/", "level": 5}).status_code == 422


# --- crawl levels ---
def test_level_1():
    run, pages, raw = crawl(level=1)
    assert run["status"] == "completed"
    fetched = [k for k, p in pages.items() if p["fetched_at"]]
    assert fetched == ["/"]
    assert pages["/docs/"]["reason"] == "beyond level 1"


def test_levels_2_3_4():
    fetched = {}
    for lvl in (2, 3, 4):
        _, pages, _ = crawl(level=lvl)
        fetched[lvl] = {k for k, p in pages.items() if p["status"] == "ok"}
    assert {"/docs/", "/about", "/blog/post-1", "/loop-a", "/docs/a"} <= fetched[2]
    assert not ({"/docs/b", "/docs/deep-1", "/loop-b", "/blog/post-2"} & fetched[2])
    assert {"/docs/b", "/docs/deep-1", "/loop-b", "/blog/post-2"} <= fetched[3]
    assert "/docs/deep-2" not in fetched[3]
    assert "/docs/deep-2" in fetched[4]
    _, pages, _ = crawl(level=4)
    assert pages["/docs/deep-3"]["reason"] == "beyond level 4"


def test_path_restriction():
    _, pages, _ = crawl(level=4, path_prefix="/docs/")
    ok = {k for k, p in pages.items() if p["status"] == "ok"}
    assert all(k == "/" or k.startswith("/docs/") for k in ok)
    assert pages["/about"]["reason"] == "outside path /docs/"


def test_duplicates_and_reasons():
    _, pages, raw = crawl(level=4)
    urls = [p["url"] for p in raw]
    assert len(urls) == len(set(urls))
    assert not any("#" in u or "utm_" in u or "ref=" in u for u in urls)
    assert pages["/go-docs"]["status"] == "duplicate" and "already crawled" in pages["/go-docs"]["reason"]
    dups = {k for k in ("/alias", "/about") if pages[k]["status"] == "duplicate"}
    assert len(dups) == 1 and "same content as" in pages[dups.pop()]["reason"]
    assert pages["/missing"]["status"] == "failed" and pages["/missing"]["reason"] == "HTTP 404"
    assert pages["/file.pdf"]["status"] == "skipped"
    assert pages["/api-data"]["status"] == "skipped" and "not HTML" in pages["/api-data"]["reason"]
    assert pages["/to-external"]["status"] == "skipped" and "another host" in pages["/to-external"]["reason"]
    assert pages["/to-metadata"]["status"] in ("failed", "skipped")
    assert pages["/protected"]["status"] == "failed" and pages["/protected"]["reason"] == "HTTP 401"
    assert "different host" in pages["https://example.com/elsewhere"]["reason"]


def test_alias_is_duplicate_deterministic():
    """Spec says /alias is the duplicate (BFS-first /about wins). Check across 3 runs."""
    states = [crawl(level=2)[1]["/alias"]["status"] for _ in range(3)]
    assert states == ["duplicate"] * 3, states


def test_page_limit():
    _, pages, raw = crawl(level=4, page_limit=5)
    fetched = [p for p in raw if p["fetched_at"]]
    assert len(fetched) == 5
    assert any(p["reason"] == "page limit reached (5)" for p in raw)


# --- JS rendering ---
def test_js_rendering():
    _, static, _ = crawl(level=2)
    assert static["/js-page"]["eligible"] == 0 and "too little text" in static["/js-page"]["reason"]
    _, js, _ = crawl(level=3, render_js=True, timeout=180)
    assert js["/js-page"]["eligible"] == 1
    assert "/js-only-link" in js and js["/js-only-link"]["status"] == "ok"


def test_cancellation():
    r = requests.post(f"{API}/runs", json={"start_url": SITE + "/", "level": 4, "render_js": True}).json()
    CREATED_RUNS.append(r["id"])
    time.sleep(0.5)
    c = requests.post(f"{API}/runs/{r['id']}/cancel")
    assert c.status_code == 200, c.text
    for _ in range(40):
        run = requests.get(f"{API}/runs/{r['id']}").json()
        if run["status"] != "running":
            break
        time.sleep(0.5)
    assert run["status"] == "cancelled"
    pages = requests.get(f"{API}/runs/{r['id']}/pages").json()
    assert not [p for p in pages if p["status"] in ("queued", "fetching")]
    # cancel again -> 409
    assert requests.post(f"{API}/runs/{r['id']}/cancel").status_code == 409


# --- page detail / export ---
def test_page_detail_and_export():
    run, pages, raw = crawl(level=2)
    home = pages["/"]
    d = requests.get(f"{API}/runs/{run['id']}/pages/{home['id']}").json()
    assert d["title"] == "Home" and d["text"] and isinstance(d["chunks"], list) and d["chunks"]
    assert requests.get(f"{API}/runs/{run['id']}/pages/nope").status_code == 404
    eligible = [p["id"] for p in raw if p["eligible"]]
    r = requests.post(f"{API}/runs/{run['id']}/export", json={"page_ids": eligible})
    assert r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "")
    e = r.json()
    assert e["version"] == 1 and len(e["sources"]) == len(eligible)
    assert all(s["type"] == "url" and s["category"] == "127.0.0.1:8766" for s in e["sources"])
    assert SECRET not in r.text
    assert requests.post(f"{API}/runs/{run['id']}/export", json={"page_ids": []}).status_code == 422
    inel = [p["id"] for p in raw if not p["eligible"]][:2]
    assert requests.post(f"{API}/runs/{run['id']}/export", json={"page_ids": inel}).status_code == 422


def test_runs_list_and_delete():
    run, _, _ = crawl(level=1)
    ids = [r["id"] for r in requests.get(f"{API}/runs").json()]
    assert run["id"] in ids
    assert requests.delete(f"{API}/runs/{run['id']}").status_code == 200
    assert requests.get(f"{API}/runs/{run['id']}").status_code == 404
    assert requests.get(f"{API}/runs/{run['id']}/pages").status_code == 404


# --- BridgeBot publish via stub ---
def test_bridgebot_flow():
    requests.post(f"{STUB}/api/_stub/reset")
    requests.post(f"{API}/bridgebot/disconnect")
    run, pages, raw = crawl(level=2)
    ids = [p["id"] for p in raw if p["eligible"]]
    # not connected
    assert requests.post(f"{API}/runs/{run['id']}/bridgebot/diff", json={"instance_id": "ws-test", "page_ids": ids}).status_code == 409
    bad = requests.post(f"{API}/bridgebot/connect", json={"base_url": STUB, "email": "admin@example.com", "password": "nope"})
    assert bad.status_code == 401 and "detail" in bad.json()
    ok = requests.post(f"{API}/bridgebot/connect", json={"base_url": STUB, "email": "admin@example.com", "password": "stub-password"})
    assert ok.status_code == 200, ok.text
    st = ok.json()
    assert st["connected"] and {i["id"] for i in st["instances"]} == {"ws-test", "ws-other"}
    assert "token" not in ok.text.lower() or "stub-token" not in ok.text
    diff = requests.post(f"{API}/runs/{run['id']}/bridgebot/diff", json={"instance_id": "ws-test", "page_ids": ids}).json()
    assert all(d["state"] == "new" for d in diff) and len(diff) == len(ids)
    assert requests.post(f"{API}/runs/{run['id']}/bridgebot/diff", json={"instance_id": "ws-bad", "page_ids": ids}).status_code == 422
    pub = requests.post(f"{API}/runs/{run['id']}/bridgebot/publish", json={"instance_id": "ws-test", "page_ids": ids}).json()
    assert pub["imported"] == len(ids) and not pub["errors"] and not pub["not_applied"]
    diff = requests.post(f"{API}/runs/{run['id']}/bridgebot/diff", json={"instance_id": "ws-test", "page_ids": ids}).json()
    assert all(d["state"] == "unchanged" for d in diff)
    # CHANGED: edit in the stub
    tok = requests.post(f"{STUB}/api/auth/login", json={"email_or_username": "admin@example.com", "password": "stub-password"}).json()["token"]
    srcs = requests.get(f"{STUB}/api/knowledge/sources", headers={"Authorization": f"Bearer {tok}", "X-Instance-ID": "ws-test"}).json()
    target = srcs[0]
    requests.patch(f"{STUB}/api/_stub/sources/{target['id']}", json={"content": "old", "category": "Kept", "priority": 2})
    diff = requests.post(f"{API}/runs/{run['id']}/bridgebot/diff", json={"instance_id": "ws-test", "page_ids": ids}).json()
    changed = [d for d in diff if d["state"] == "changed"]
    assert len(changed) == 1 and changed[0]["source"]["id"] == target["id"]
    pub = requests.post(f"{API}/runs/{run['id']}/bridgebot/publish", json={"instance_id": "ws-test", "page_ids": ids}).json()
    assert pub["updated"] == 1 and pub["imported"] == 0 and not pub["not_applied"]
    srcs2 = {s["id"]: s for s in requests.get(f"{STUB}/api/knowledge/sources", headers={"Authorization": f"Bearer {tok}", "X-Instance-ID": "ws-test"}).json()}
    assert len(srcs2) == len(srcs)
    t = srcs2[target["id"]]
    assert t["category"] == "Kept" and t["priority"] == 2 and t["content"] != "old"
    # disconnect
    st = requests.post(f"{API}/bridgebot/disconnect").json()
    assert st["connected"] is False
    assert requests.get(f"{API}/bridgebot/status").json()["connected"] is False
    requests.post(f"{STUB}/api/_stub/reset")


def test_secret_never_in_logs_or_seen_by_test_site():
    logs = "".join(open(f, errors="ignore").read() for f in glob.glob("/var/log/supervisor/backend.*.log"))
    assert SECRET not in logs
    seen = requests.get(f"{SITE}/seen-headers").json()
    assert not any(s["bypass"] for s in seen)
