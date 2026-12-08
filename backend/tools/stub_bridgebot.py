"""In-memory stand-in for the BridgeBot endpoints the crawler uses. It mirrors BridgeBot's
behaviour from ican-group/discord-pro backend/server.py: login response, X-Instance-ID access,
import grouping/dedup by group_id, canonical_url for type=url, and PUT keeping id, category,
priority, is_active. It is NOT BridgeBot: no ParadeDB, BM25 or pgvector indexing.

Run:  uvicorn tools.stub_bridgebot:app --port 8765   (from backend/)
Login: admin@example.com / stub-password   workspaces: ws-test, ws-other
"""
import re
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from crawler.urls import bridgebot_canonical

app = FastAPI()
TOKEN = "stub-token-" + uuid.uuid4().hex
INSTANCES = [{"id": "ws-test", "name": "Crawler test workspace"}, {"id": "ws-other", "name": "Other workspace"}]
SOURCES: dict[str, dict] = {}
_PART = re.compile(r"\s*\(part (\d+)/(\d+)\)$")


def _auth(authorization, instance):
    if authorization != f"Bearer {TOKEN}":
        raise HTTPException(401, "Not authenticated")
    if not instance:
        raise HTTPException(400, "X-Instance-ID header required")
    if instance not in {i["id"] for i in INSTANCES}:
        raise HTTPException(403, "Access denied to this instance")
    return instance


class Login(BaseModel):
    email_or_username: str
    password: str


@app.post("/api/auth/login")
def login(body: Login):
    if body.email_or_username.lower() != "admin@example.com" or body.password != "stub-password":
        raise HTTPException(401, "Invalid credentials")
    return {"token": TOKEN, "user": {"id": "u1", "email": "admin@example.com", "role": "superadmin"},
            "instances": INSTANCES}


@app.get("/api/knowledge/sources")
def sources(authorization: str = Header(None), x_instance_id: str = Header(None)):
    inst = _auth(authorization, x_instance_id)
    return [{k: v for k, v in s.items() if k != "import_key"} for s in SOURCES.values() if s["instance_id"] == inst]


class ImportBody(BaseModel):
    version: int = 1
    sources: list[dict]


def _join(parts):
    text = parts[0] if parts else ""
    for prev, cur in zip(parts, parts[1:]):
        text += cur if (not prev or not cur or prev[-1].isspace() or cur[0].isspace() or len(prev) >= 8000) \
            else "\n\n" + cur
    return text


@app.post("/api/knowledge/import")
def do_import(body: ImportBody, authorization: str = Header(None), x_instance_id: str = Header(None)):
    inst = _auth(authorization, x_instance_id)
    if body.version != 1 or not body.sources:
        raise HTTPException(422, "bad file")
    groups: dict[str, list] = {}
    for i, row in enumerate(body.sources):
        groups.setdefault(str(row.get("group_id") or row.get("id") or f"row-{i}"), []).append(row)
    known = {s["id"] for s in SOURCES.values() if s["instance_id"] == inst} | \
            {s["import_key"] for s in SOURCES.values() if s["instance_id"] == inst and s["import_key"]}
    imported = skipped = 0
    for key, rows in groups.items():
        if key in known:
            skipped += 1
            continue
        rows.sort(key=lambda r: int(m.group(1)) if (m := _PART.search(r.get("title") or "")) else 0)
        first = rows[0]
        url = (first.get("url") or "").strip() or None
        kind = first.get("type") if first.get("type") in {"faq", "tech_note", "url", "document"} else "document"
        sid = str(uuid.uuid4())
        SOURCES[sid] = {
            "id": sid, "instance_id": inst, "type": kind,
            "title": _PART.sub("", first.get("title") or "").strip()[:300] or "Untitled",
            "content": _join([r.get("content") or "" for r in rows]), "tags": [],
            "priority": max(0, min(2, int(first.get("priority") or 0))), "is_active": first.get("is_active") is not False,
            "url": url, "canonical_url": bridgebot_canonical(url) if kind == "url" and url else None,
            "filename": None, "created_at": first.get("created_at"), "updated_at": None,
            "category": (first.get("category") or "").strip()[:80], "import_key": key,
        }
        known.add(key)
        imported += 1
    return {"rows": len(body.sources), "articles": len(groups), "imported": imported,
            "skipped_existing": skipped, "incomplete": [], "categories": {}, "embeddings_pending": imported}


class Update(BaseModel):
    title: str | None = None
    content: str | None = None
    priority: int | None = None
    category: str | None = None


@app.put("/api/knowledge/sources/{source_id}")
def update(source_id: str, body: Update, authorization: str = Header(None), x_instance_id: str = Header(None)):
    inst = _auth(authorization, x_instance_id)
    s = SOURCES.get(source_id)
    if not s or s["instance_id"] != inst:
        raise HTTPException(404, "Source not found")
    s.update({k: v for k, v in body.model_dump().items() if v is not None})
    s["updated_at"] = datetime.now(timezone.utc).isoformat()
    return s


@app.patch("/api/_stub/sources/{source_id}")
def stub_edit(source_id: str, body: dict):
    """Test helper: simulate edits made inside BridgeBot (category, priority, is_active, content)."""
    SOURCES[source_id].update(body)
    return SOURCES[source_id]


@app.post("/api/_stub/reset")
def stub_reset():
    SOURCES.clear()
    return {"ok": True}
