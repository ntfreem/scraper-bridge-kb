"""Optional BridgeBot publishing. Uses BridgeBot's existing endpoints (verified against
ican-group/discord-pro backend/server.py):
  POST /api/auth/login            {email_or_username, password} -> {token, instances}
  GET  /api/auth/me               -> {instances}
  GET  /api/knowledge/sources     (X-Instance-ID) -> entries incl. type, url, canonical_url, content
  POST /api/knowledge/import      (X-Instance-ID) version-1 file; new entries, dedup by group_id
  PUT  /api/knowledge/sources/id  (X-Instance-ID) {title, content}; keeps id, category, priority,
                                  is_active and Zendesk links, rebuilds BM25 + pgvector parts
"""
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

from .config import Settings
from .export import build_export, page_url, page_title
from .extract import KB_MAX_TEXT_CHARS
from .urls import bridgebot_canonical

IMPORT_BATCH_PAGES = 200
LIST_CAP = 2000          # BridgeBot's GET /api/knowledge/sources returns at most this many entries
KB_CACHE_SECONDS = 120   # the browser reuses one listing per workspace for this long
_SUMMARY_KEYS = ("id", "type", "title", "url", "canonical_url", "category", "priority", "is_active", "tags",
                 "filename", "created_at", "updated_at")


class BridgeBotError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


class BridgeBotClient:
    """Holds one session in memory only; the password is never stored, the token never leaves the server."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self.base_url = ""
        self.email = ""
        self.token = ""
        self.instances: list[dict] = []
        self._kb_cache: dict[str, tuple[float, str, list[dict]]] = {}

    @property
    def connected(self) -> bool:
        return bool(self.token)

    def status(self) -> dict:
        return {"connected": self.connected, "base_url": self.base_url, "email": self.email,
                "instances": self.instances}

    def disconnect(self):
        self.base_url = self.email = self.token = ""
        self.instances = []
        self._kb_cache = {}

    def _validate_base(self, base_url: str) -> str:
        base = base_url.strip().rstrip("/")
        if base.endswith("/api"):
            base = base[:-4]
        p = urlsplit(base)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            raise BridgeBotError("Enter the BridgeBot base URL, e.g. https://bridgebot.example.com", 422)
        local = p.hostname in ("localhost", "127.0.0.1", "::1")
        if p.scheme == "http" and not (local or self.settings.bridgebot_allow_http):
            raise BridgeBotError("BridgeBot must be reached over https (set BRIDGEBOT_ALLOW_HTTP=true to override)", 422)
        return base

    async def _request(self, method: str, path: str, instance_id: str | None = None, base: str | None = None,
                       token: str | None = None, **kwargs) -> dict | list:
        headers = {}
        if token or self.token:
            headers["Authorization"] = f"Bearer {token or self.token}"
        if instance_id:
            headers["X-Instance-ID"] = instance_id
        try:
            async with httpx.AsyncClient(timeout=180.0, transport=self.transport, follow_redirects=False,
                                         trust_env=False) as http:
                resp = await http.request(method, f"{base or self.base_url}{path}", headers=headers, **kwargs)
        except httpx.HTTPError as e:
            raise BridgeBotError(f"BridgeBot unreachable: {type(e).__name__}")
        if resp.status_code == 401 and not base:
            self.disconnect()
            raise BridgeBotError("BridgeBot session expired; connect again", 401)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail")
            except Exception:
                detail = resp.text[:200]
            raise BridgeBotError(f"BridgeBot {method} {path} -> {resp.status_code}: {detail}",
                                 resp.status_code if resp.status_code in (401, 403, 404, 409, 422) else 502)
        return resp.json()

    async def connect(self, base_url: str, email: str, password: str) -> dict:
        base = self._validate_base(base_url)
        data = await self._request("POST", "/api/auth/login", base=base, token="-",
                                   json={"email_or_username": email, "password": password})
        token = data.get("token") if isinstance(data, dict) else None
        if not token:
            raise BridgeBotError("BridgeBot login did not return a token")
        self.base_url, self.email, self.token = base, email, token
        self.instances = [{"id": i["id"], "name": i.get("name") or i["id"]} for i in data.get("instances") or []]
        return self.status()

    def _require(self, instance_id: str):
        if not self.connected:
            raise BridgeBotError("Not connected to BridgeBot", 409)
        if instance_id not in {i["id"] for i in self.instances}:
            raise BridgeBotError("Unknown workspace for this BridgeBot account", 422)

    async def _kb_sources(self, instance_id: str, refresh: bool) -> tuple[str, list[dict]]:
        """Read-only: the workspace's entries, cached briefly so opening one doesn't re-download all."""
        self._require(instance_id)
        cached = self._kb_cache.get(instance_id)
        if cached and not refresh and time.monotonic() - cached[0] < KB_CACHE_SECONDS:
            return cached[1], cached[2]
        data = await self._request("GET", "/api/knowledge/sources", instance_id=instance_id)
        if not isinstance(data, list):
            raise BridgeBotError("BridgeBot returned an unexpected knowledge list")
        fetched_at = datetime.now(timezone.utc).isoformat()
        self._kb_cache[instance_id] = (time.monotonic(), fetched_at, data)
        return fetched_at, data

    async def kb_list(self, instance_id: str, refresh: bool = False) -> dict:
        fetched_at, sources = await self._kb_sources(instance_id, refresh)
        entries = []
        for s in sources:
            row = {k: s.get(k) for k in _SUMMARY_KEYS}
            content = s.get("content") or ""
            row["content_chars"] = len(content)
            row["snippet"] = " ".join(content[:240].split())
            entries.append(row)
        return {"instance_id": instance_id, "fetched_at": fetched_at, "count": len(entries),
                "capped": len(entries) >= LIST_CAP, "cap": LIST_CAP, "entries": entries}

    async def kb_entry(self, instance_id: str, source_id: str) -> dict:
        _, sources = await self._kb_sources(instance_id, False)
        found = next((s for s in sources if s.get("id") == source_id), None)
        if found is None:  # added since the cached listing, or beyond it: look once more
            _, sources = await self._kb_sources(instance_id, True)
            found = next((s for s in sources if s.get("id") == source_id), None)
        if found is None:
            raise BridgeBotError("Entry not found in this workspace's listing", 404)
        entry = {k: found.get(k) for k in _SUMMARY_KEYS}
        entry["content"] = found.get("content") or ""
        entry["content_chars"] = len(entry["content"])
        return entry

    async def diff(self, instance_id: str, pages: list[dict]) -> list[dict]:
        self._require(instance_id)
        sources = await self._request("GET", "/api/knowledge/sources", instance_id=instance_id)
        by_canonical: dict[str, list[dict]] = {}
        for s in sources:
            if s.get("type") != "url":
                continue
            key = s.get("canonical_url") or (bridgebot_canonical(s["url"]) if s.get("url") else None)
            if key:
                by_canonical.setdefault(key, []).append(s)
        out = []
        for page in pages:
            canonical = bridgebot_canonical(page_url(page))
            matches = by_canonical.get(canonical, [])
            item = {"page_id": page["id"], "url": page_url(page), "canonical_url": canonical,
                    "title": page_title(page), "state": "new", "source": None, "note": ""}
            if matches:
                s = matches[0]
                same = (s.get("content") or "") == (page.get("text") or "")[:KB_MAX_TEXT_CHARS] \
                    and (s.get("title") or "") == page_title(page)
                item["state"] = "unchanged" if same else "changed"
                item["source"] = {k: s.get(k) for k in ("id", "title", "category", "priority", "is_active", "updated_at")}
                if len(matches) > 1:
                    item["note"] = f"{len(matches)} BridgeBot entries share this URL; the first is used"
            out.append(item)
        return out

    async def publish(self, instance_id: str, run: dict, pages: list[dict], category: str, priority: int) -> dict:
        before = await self.diff(instance_id, pages)
        by_id = {p["id"]: p for p in pages}
        new_pages = [by_id[d["page_id"]] for d in before if d["state"] == "new"]
        changed = [d for d in before if d["state"] == "changed"]
        import_results = []
        for i in range(0, len(new_pages), IMPORT_BATCH_PAGES):
            payload = build_export(run, new_pages[i:i + IMPORT_BATCH_PAGES], category, priority)
            import_results.append(await self._request("POST", "/api/knowledge/import", instance_id=instance_id,
                                                      json={"version": payload["version"], "sources": payload["sources"]}))
        updated, errors = 0, []
        for d in changed:
            page = by_id[d["page_id"]]
            try:
                await self._request("PUT", f"/api/knowledge/sources/{d['source']['id']}", instance_id=instance_id,
                                    json={"title": page_title(page), "content": (page.get("text") or "")[:KB_MAX_TEXT_CHARS]})
                updated += 1
            except BridgeBotError as e:
                errors.append({"page_id": d["page_id"], "url": d["url"], "error": str(e)})
        after = await self.diff(instance_id, pages)
        self._kb_cache.pop(instance_id, None)
        return {
            "imported": sum(r.get("imported", 0) for r in import_results),
            "skipped_existing": sum(r.get("skipped_existing", 0) for r in import_results),
            "embeddings_pending": sum(r.get("embeddings_pending", 0) for r in import_results),
            "updated": updated,
            "unchanged": sum(1 for d in before if d["state"] == "unchanged"),
            "errors": errors,
            "not_applied": [d for d in after if d["state"] != "unchanged"],
            "after": after,
        }
