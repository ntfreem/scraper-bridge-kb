import uuid

from .extract import export_parts, KB_MAX_TEXT_CHARS
from .store import now_iso
from .urls import bridgebot_canonical, group_id_for, netloc_of

EXPORT_VERSION = 1


def page_url(page: dict) -> str:
    return page.get("final_url") or page["url"]


def page_title(page: dict) -> str:
    return (page.get("title") or "").strip()[:300] or page_url(page)


def default_category(run: dict) -> str:
    return (run["settings"].get("category") or "").strip() or netloc_of(run["start_url"])


def build_export(run: dict, pages: list[dict], category: str | None = None, priority: int = 0) -> dict:
    """BridgeBot knowledge export, version 1 (spec 014): one row per part of up to 8,000 chars.
    The file can be imported with BridgeBot's Knowledge Base -> Import."""
    category = (category if category is not None else default_category(run)).strip()[:80]
    priority = max(0, min(2, int(priority)))
    rows = []
    for page in pages:
        url = page_url(page)
        canonical = bridgebot_canonical(url)
        gid = group_id_for(canonical)
        title = page_title(page)
        parts = export_parts((page.get("text") or "")[:KB_MAX_TEXT_CHARS])
        for i, part in enumerate(parts, 1):
            rows.append({
                "id": gid if i == 1 else str(uuid.uuid5(uuid.NAMESPACE_URL, f"{gid}:{i}")),
                "type": "url",
                "title": f"{title} (part {i}/{len(parts)})" if len(parts) > 1 else title,
                "content": part,
                "url": url,
                "priority": priority,
                "group_id": gid,
                "total_parts": len(parts),
                "is_active": True,
                "created_at": page.get("fetched_at") or now_iso(),
                "category": category,
            })
    return {
        "version": EXPORT_VERSION,
        "exported_at": now_iso(),
        "source_instance_id": "bridgebot-knowledge-crawler",
        "count": len(rows),
        "sources": rows,
        "crawler": {"run_id": run["id"], "start_url": run["start_url"], "level": run["settings"].get("level"),
                    "pages": len(pages)},
    }
