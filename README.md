# BridgeBot Knowledge Crawler

A standalone tool that crawls a website, lets you review every discovered URL, its extracted text
and the search parts BridgeBot would create from it, and exports the selected pages as JSON. You can
also publish selected pages to a BridgeBot workspace, but that is optional and happens only when you
click Publish. Crawling, review and export never contact BridgeBot.

- **Backend:** FastAPI (`backend/server.py`, crawler in `backend/crawler/`). It also serves the built UI.
- **UI:** React (`frontend/`), built into `frontend/build`.
- **Storage:** one SQLite file owned by the crawler, `backend/data/crawler.sqlite3` (set `CRAWLER_DATA_DIR` to move it). Runs and previews survive restarts. A run that was in progress during a restart shows as *interrupted*.

## Start locally

Requirements: Python 3.11+, Node 18+ with yarn.

```bash
./scripts/start-local.sh
# then open http://127.0.0.1:8001
```

The script creates `backend/.venv`, installs `backend/requirements.min.txt`, tries to install
Chromium for JavaScript rendering, copies `.env.example` to `.env` if needed, builds the UI with an
empty `REACT_APP_BACKEND_URL` (so the UI calls `/api` on the same origin) and runs:

```bash
cd backend && .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001
```

There is no sign-in, so keep it bound to `127.0.0.1`, or put it behind your own access control.

Manual steps if you prefer:

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.min.txt
.venv/bin/python -m playwright install chromium        # optional, for JavaScript rendering
cp .env.example .env
cd ../frontend && yarn install && REACT_APP_BACKEND_URL= yarn build
cd ../backend && .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8001
```

## Using it

1. Enter the starting URL and click **Test access**. It fetches only that page and shows the HTTP status, title, a preview of the extracted text, and any error.
2. Choose a level. **L1** fetches the starting page only. **L2**, **L3** and **L4** follow links one, two or three hops away. You can also set a path restriction (for example `/docs/`), a page limit (the most pages fetched), and JavaScript rendering. Then click **Start crawl**. Progress updates live, and **Cancel crawl** stops it straight away.
3. Review the results. Every discovered URL is listed with its level and status (`ok`, `skipped`, `duplicate`, `failed`, `cancelled`) and the reason for that status. The reasons include: different host, outside the path, beyond the level, page limit reached, not HTML, file type, HTTP error, blocked address, redirects to an already-crawled URL, and same content as another page. **Inspect** shows the title, the extracted text and the proposed search parts. These are split with BridgeBot's own chunker: about 900 characters with 150 characters of overlap.
4. Select pages, one by one or with the header checkbox for all eligible pages, then click **Export JSON**.

### Crawl rules

- The crawl stays on the starting host (same host and port). URLs are deduplicated after removing the fragment and tracking parameters (`utm_*`, `gclid`, `fbclid`, `ref` and the rest, the same list as BridgeBot). Link loops therefore end, and a redirect to a URL that is already crawled is marked as a duplicate.
- The starting page is always fetched. The path restriction applies to the links followed from it.
- A page is eligible for export or publishing when it returned HTML with at least 50 characters of text. Scripts, styles, nav, header, footer and aside are removed (as BridgeBot's own URL scraper does). If a `<main>` or `<article>` element has 200 or more characters, only its text is used.

### Outbound safety

Every request and every redirect hop is checked before it is sent. Only `http` and `https` are
allowed, URLs with embedded credentials are refused, and the host must resolve only to public
addresses. Loopback, private, link-local (including cloud metadata `169.254.169.254`), CGNAT and
reserved ranges are blocked. To crawl a local or intranet site, list its exact `host:port` in
`CRAWLER_ALLOWED_PRIVATE_HOSTS`. With JavaScript rendering, the browser's requests go through the
same checks, including subresources and each redirect hop. Images, media, fonts and service
workers are blocked.

Known limit: the address check resolves DNS just before the request. It does not pin the resolved
IP, so a hostile DNS server could in theory answer differently a moment later (DNS rebinding). For
an internal tool aimed at sites you choose, this is accepted.

### Vercel Deployment Protection

For Vercel projects you administer, set these in `backend/.env`:

```
VERCEL_BYPASS_SECRET=<Protection Bypass for Automation secret>
VERCEL_BYPASS_ORIGIN=https://your-project.vercel.app
```

The secret is sent as the `x-vercel-protection-bypass` header only to requests whose origin
exactly matches that HTTPS origin. It is never sent to other hosts, subdomains, other ports, plain
http, or redirect targets outside that origin, and this holds for both the static and the
JavaScript fetcher. A non-https or path-bearing origin disables the bypass, and the header shows
"misconfigured". The secret is never logged or returned by the API. Any occurrence in extracted
text, titles or errors is replaced with `[redacted]` before it is stored, so it can't appear in
previews or exports.

## Export format

The export is BridgeBot's own Knowledge Base file, **version 1** (BridgeBot spec 014). You can
import it directly with BridgeBot → Knowledge Base → Import:

```json
{"version": 1, "exported_at": "…", "source_instance_id": "bridgebot-knowledge-crawler", "count": 3,
 "sources": [{"id": "bbcrawler:…", "type": "url", "title": "…", "content": "…", "url": "https://…",
              "priority": 0, "group_id": "bbcrawler:<sha256 of canonical URL>", "total_parts": 1,
              "is_active": true, "created_at": "…", "category": "docs.example.com"}],
 "crawler": {"run_id": "…", "start_url": "…", "level": 2, "pages": 3}}
```

Pages longer than 8,000 characters become several rows titled `… (part i/n)`, split exactly as
BridgeBot's exporter does (cut after whitespace), so BridgeBot rebuilds the text without loss. The
`group_id` comes from the canonical URL, so importing the same page twice is skipped by BridgeBot.
The category defaults to the crawl host.

## Optional: publishing to BridgeBot

Click **BridgeBot (optional)** in the header and enter the base URL, email and password. The
crawler logs in with `POST /api/auth/login` and keeps the token in memory only: it is not written to
disk and is gone after a restart. The password is not stored. Plain http is accepted only for
localhost, unless `BRIDGEBOT_ALLOW_HTTP=true`.

**Publish…** asks you for a workspace, then compares each selected page with that workspace's URL
entries, matched by BridgeBot's canonical URL:

- **new**: there is no URL entry with this canonical URL. It is published through `POST /api/knowledge/import` (the version-1 file above), with type `url`, the URL (BridgeBot computes the canonical URL from it), and the category and priority you choose.
- **changed**: the title or text differs. It is refreshed in place with `PUT /api/knowledge/sources/{id}` and only `{title, content}`. BridgeBot keeps the source ID, category, priority, active status and Zendesk links, and rebuilds the BM25 and vector parts.
- **unchanged**: nothing is sent.

After publishing, the crawler compares again and reports any page that still differs. BridgeBot
does all database writes and indexing. See `docs/bridgebot-integration.md` for the compatibility
analysis and its limits.

### Browsing what is already in BridgeBot

Once connected, **Knowledge base** in the header lists a workspace's existing entries, read-only:
title, type, URL or file name, category, priority, active status, size and last update, with
search and filters by type, category and status. **Inspect** shows an entry's stored text and an
estimate of its search parts. Nothing is written to BridgeBot from this view.

The list comes from `GET /api/knowledge/sources` and is cached for two minutes per workspace
(**Refresh** fetches it again; publishing clears it). BridgeBot returns at most 2,000 entries, so a
larger workspace shows a warning that the list may be incomplete.

## Configuration

See `backend/.env.example`. Every setting is optional.

## Tests

```bash
cd backend && .venv/bin/python -m pytest tests -q -n 0     # drop "-n 0" if pytest-xdist is not installed
```

`tests/test_crawler.py` runs against a controlled site (`backend/tools/test_site.py`) and a BridgeBot
stub (`backend/tools/stub_bridgebot.py`), both started in-process. It covers:

- all four levels, the path restriction, duplicates, loops and redirects, and the page limit
- cancellation and JavaScript rendering
- blocked private addresses
- bypass-secret scoping
- an export round trip
- publish as new, then refresh in place while keeping category, priority and active status

To try the UI against the controlled site by hand:

```bash
cd backend
.venv/bin/uvicorn tools.test_site:app --port 8766 &          # add 127.0.0.1:8766 to CRAWLER_ALLOWED_PRIVATE_HOSTS
.venv/bin/uvicorn tools.stub_bridgebot:app --port 8765 &     # BridgeBot stub: admin@example.com / stub-password
```
