# Requirements: BridgeBot Knowledge Crawler

## Core Value
User's words: "Build a standalone BridgeBot Knowledge Crawler as a complete, exportable codebase. Include the crawler, backend, web UI, dependency files, configuration example and local startup instructions. Serve the UI from the backend so I can start the app and open it in a browser. I'll handle the GitHub export and any deployment myself."
"The agent must run independently. I should be able to crawl a website, inspect the results and export selected pages with no BridgeBot connection. BridgeBot integration is optional and should be used only when I explicitly publish."

## Personas & Roles
- The user's team, for internal use.

## Features
### Crawl controls
- Let me enter a starting URL and choose level 1–4. Level 1 fetches the starting page only. Levels 2–4 follow links up to one, two or three hops.
- Default to the starting host. Let me restrict the crawl to a path such as /docs/ and set a page limit. Deduplicate URLs, handle link loops, show progress and allow cancellation.
- Add a Test access button that fetches just the starting page and shows the HTTP status, page title, extracted text preview and any error.
- Offer normal JavaScript rendering for pages that need it. For Vercel projects I administer, support an optional automation secret stored server-side. Send it only to the explicitly configured HTTPS origin. Apply outbound URL checks to requests and redirects, and keep secrets out of logs, previews and exports.

### Review UI
- Show every discovered URL, its crawl level and its status, including why it was skipped or failed.
- Let me open each result to see its title, extracted text and proposed search chunks. Let me select individual pages or all eligible pages.
- Persist runs and previews in agent-owned local storage so I can review them after a restart. Allow selected pages to be exported as JSON.

### Optional BridgeBot publishing
- BridgeBot codebase: https://github.com/ican-group/discord-pro (a cloned copy is at /app/reference/bridgebot, for reading only).
- Inspect BridgeBot's actual import API and file format before implementing publishing. Reuse an existing workspace-scoped import path if it preserves the URL source type, canonical URL and category. Verify compatibility rather than assuming it.
- When connected, let me choose a workspace, see which pages are new, changed or unchanged, and explicitly publish selected pages. BridgeBot should own database writes and indexing through its existing ParadeDB BM25 and pgvector pipeline.
- Refresh in place only if BridgeBot supports preserving the source ID, category, priority, active status and Zendesk links. If an API change is needed, document it separately and deliver the standalone crawler, review UI and export first.

## Critical user flow
Test access -> crawl -> review results -> select pages -> export JSON (optionally publish to BridgeBot).

## Verification (user's words)
- Test all four crawl levels, path restrictions, duplicate links, page limits, cancellation and credential handling against a controlled site.
- Click through the UI locally and verify that crawling, reviewing and exporting work with BridgeBot disconnected.
- If publishing is supported, verify it in an isolated BridgeBot workspace. Report the exact startup command, local UI URL and any integration limitations.
