# BridgeBot integration notes

Checked against `ican-group/discord-pro` at commit `d590e20` (`backend/server.py`, spec 014).

## Endpoints used, and why

| Need | BridgeBot endpoint | Verified behaviour |
|---|---|---|
| Sign in, list workspaces | `POST /api/auth/login` `{email_or_username, password}` | Returns `token` and the `instances` the user can access (all of them for a superadmin). A user with no workspace gets a 403. |
| Workspace scoping | `Authorization: Bearer <token>` + `X-Instance-ID` | `get_instance_access` checks that the user is assigned to the workspace. |
| Compare | `GET /api/knowledge/sources` | Up to 2,000 entries, including `type`, `url`, `canonical_url`, `title`, `content`, `category`, `priority`, `is_active`. |
| Create | `POST /api/knowledge/import` (version-1 file) | Keeps `type=url`, `url`, `category`, `priority`, `is_active`. Computes `canonical_url = _canonical_url(url)` for URL entries. Stores `group_id` as `import_key` and skips groups that already exist. Writes the BM25 parts immediately and adds pgvector embeddings in the background. |
| Refresh in place | `PUT /api/knowledge/sources/{id}` `{title, content}` | `_pg_update_source` updates only the given columns, so the id, category, priority, is_active and the Zendesk links (`zendesk_kb_links` keyed by source_id) are kept. It calls `_index_source_chunks` to rebuild the BM25 and vector parts. |

No BridgeBot API change was needed.

## How pages are matched

The crawler uses a copy of BridgeBot's `_canonical_url`, which drops tracking parameters and the
fragment. A selected page matches a BridgeBot entry of `type == "url"` with the same `canonical_url`
(or, if that is empty, the canonical form of its `url`). Pages are compared on the exact title
(after BridgeBot's 300-character cut) and the exact content.

## Limitations

- **The live test against a real BridgeBot is still to do.** Publishing was verified only against `backend/tools/stub_bridgebot.py`, which copies the behaviour of the endpoints listed above (import grouping and dedup, canonical URL, PUT keeping fields). The stub does not run ParadeDB, BM25 or pgvector.
- Only the first 2,000 entries of a workspace are compared: that is the cap on BridgeBot's list endpoint. In a bigger workspace, an existing page beyond that cap shows as new. Import then skips it by `group_id`, but only if it was first published by this crawler. The skip appears as `skipped_existing` in the result, and the second comparison flags it.
- A URL entry first added with BridgeBot's "Add URL" has no `import_key`. If its canonical URL is beyond the 2,000-entry cap, importing would create a second entry. Below the cap it is matched and refreshed in place.
- `PUT` builds embeddings synchronously, so refreshing many long pages takes a while. Pages are sent one at a time, with a 180-second timeout per request.
- A BridgeBot API key (`bbk_…`) can't be used. Those keys only authorise BridgeBot's external chat API, not the knowledge endpoints.
- When BridgeBot returns 401 (session expired), the crawler disconnects and asks you to connect again.
