# PRD: BridgeBot Knowledge Crawler

## Original problem
Read /app/memory/product/requirements.md and build it: a standalone BridgeBot Knowledge Crawler, delivered as an exportable codebase (crawler, backend, web UI served by the backend, dependency files, config example, startup instructions). Crawling, review and export must work without BridgeBot. Publishing to BridgeBot is optional and explicit.

## Choices (confirmed)
SQLite local storage. Playwright JavaScript rendering, optional. BridgeBot URL, email and password entered in the UI, with the token kept in memory only. Vercel bypass secret and origin set in .env. No sign-in for the crawler. Live BridgeBot test pending: verified against a stub.

## Architecture
- backend/server.py (FastAPI, /api routes, serves frontend/build)
- backend/crawler/: config, urls (normalisation, BridgeBot canonical URL, SSRF check), fetch (httpx, checks each hop), render (Playwright, routes every request and redirect, blocks WebSockets), extract (BridgeBot chunker and export splitter), engine (BFS crawl, dedup, cancel), store (SQLite), export (BridgeBot v1 file), bridgebot (login, diff, import, PUT refresh)
- backend/tools: test_site.py (controlled site), stub_bridgebot.py
- backend/tests: test_crawler.py, test_crawler_api.py (30 passing)
- frontend: React dashboard (header, runs sidebar, config and test access, run summary, results table, page drawer, connect and publish dialogs)
- docs/bridgebot-integration.md, README.md, scripts/start-local.sh

## Implemented (2026-12-08)
- All crawl controls: test access, levels 1–4, path restriction, page limit, dedup and loops, progress, cancel, JavaScript rendering, Vercel bypass scoping, outbound checks, secret redaction
- Review UI: every URL with its status and reason, inspect drawer with chunks, selection, JSON export (BridgeBot v1 format), runs persisted across restarts
- BridgeBot publishing: connect, choose workspace, new/changed/unchanged diff, import for new pages, in-place PUT for changed pages, a second comparison after publishing

## Backlog
- P0: live publish test against a real, isolated BridgeBot workspace
- P1: DNS pinning against rebinding; robots.txt option; workspaces with more than 2,000 entries (BridgeBot list cap)
- P2: scheduled re-crawls; sitemap.xml seeding; per-run category edit in the UI
