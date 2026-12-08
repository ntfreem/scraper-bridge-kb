"""Controlled test site for the crawler.

Run:  uvicorn tools.test_site:app --port 8766   (from backend/)
Then allow it: CRAWLER_ALLOWED_PRIVATE_HOSTS=127.0.0.1:8766,localhost:8766

Link graph from /:
  L1  /
  L2  /docs/  /about  /blog/post-1  /loop-a  /alias  /go-docs (302 -> /docs/)  /missing (404)
      /file.pdf  /api-data (served as JSON)  /js-page  /to-external (302 off-site)  /to-metadata (302 private IP)
      plus duplicates: /docs/a#frag, /docs/a?utm_source=x, /about?ref=nav
  L3  /docs/b  /docs/deep-1  /loop-b  /blog/post-2 ...   (/docs/a is already L2 via /docs/a#frag)
  L4  /docs/deep-2  ;  /docs/deep-3 is level 5 (never crawled)
/protected returns 401 unless x-vercel-protection-bypass matches TEST_BYPASS_SECRET.
/seen-headers lists the header names the last requests carried (to check for leaks).
"""
import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

app = FastAPI()
SECRET = os.environ.get("TEST_BYPASS_SECRET", "test-bypass-secret-123")
SEEN: list[dict] = []
FILLER = ("This paragraph exists so the page has enough readable text to be eligible for export. "
          "It describes the product, its setup steps and common questions in plain language. ") * 3


def page(title: str, body: str, links: list[str]) -> HTMLResponse:
    anchors = "".join(f'<li><a href="{h}">{h}</a></li>' for h in links)
    html = (f"<!doctype html><html><head><title>{title}</title><script>var x=1;</script></head>"
            f"<body><header>Site header</header><nav><ul>{anchors}</ul></nav>"
            f"<main><h1>{title}</h1><p>{body}</p><p>{FILLER}</p></main><footer>Footer text</footer></body></html>")
    return HTMLResponse(html)


@app.middleware("http")
async def record(request: Request, call_next):
    SEEN.append({"path": request.url.path, "headers": sorted(request.headers.keys()),
                 "bypass": request.headers.get("x-vercel-protection-bypass") is not None})
    del SEEN[:-200]
    return await call_next(request)


@app.get("/")
def home():
    return page("Home", "Welcome to the controlled test site.", [
        "/docs/", "/about", "/blog/post-1", "/loop-a", "/alias", "/go-docs", "/missing", "/file.pdf",
        "/api-data", "/js-page", "/to-external", "/to-metadata", "/docs/a#frag", "/docs/a?utm_source=x",
        "/about?ref=nav", "https://example.com/elsewhere", "mailto:team@example.com", "/protected"])


@app.get("/docs/")
def docs():
    return page("Docs index", "Documentation landing page.", ["/docs/a", "/docs/b", "/", "/about", "/docs/long"])


@app.get("/docs/a")
def docs_a():
    return page("Docs A", "Installing the product.", ["/docs/b", "/docs/deep-1", "/docs/"])


@app.get("/docs/b")
def docs_b():
    return page("Docs B", "Configuring the product.", ["/docs/a", "/docs/b"])


@app.get("/docs/deep-1")
def deep1():
    return page("Deep 1", "Level three page.", ["/docs/deep-2"])


@app.get("/docs/deep-2")
def deep2():
    return page("Deep 2", "Level three page.", ["/docs/deep-3"])


@app.get("/docs/deep-3")
def deep3():
    return page("Deep 3", "Level five page; never fetched.", [])


@app.get("/docs/long")
def docs_long():
    paras = "".join(f"<p>Section {i}. " + ("Long reference text for multi-part export checks. " * 40) + "</p>" for i in range(30))
    return HTMLResponse(f"<!doctype html><html><head><title>Long reference</title></head><body><main>{paras}</main></body></html>")


@app.get("/about")
def about():
    return page("About", "About the company.", ["/", "/docs/"])


@app.get("/alias")
def alias():
    return about()


@app.get("/blog/post-1")
def blog():
    return page("Post 1", "A blog post.", ["/blog/post-2", "/"])


@app.get("/blog/post-2")
def blog2():
    return page("Post 2", "Another blog post.", ["/blog/post-1"])


@app.get("/loop-a")
def loop_a():
    return page("Loop A", "Loop page A.", ["/loop-b", "/loop-a"])


@app.get("/loop-b")
def loop_b():
    return page("Loop B", "Loop page B.", ["/loop-a"])


@app.get("/go-docs")
def go_docs():
    return RedirectResponse("/docs/", status_code=302)


@app.get("/to-external")
def to_external():
    return RedirectResponse("https://example.com/", status_code=302)


@app.get("/to-metadata")
def to_metadata():
    return RedirectResponse("http://169.254.169.254/latest/meta-data/", status_code=302)


@app.get("/file.pdf")
def pdf():
    return HTMLResponse("%PDF-1.4", media_type="application/pdf")


@app.get("/api-data")
def data():
    return JSONResponse({"not": "html"})


@app.get("/js-page")
def js_page():
    return HTMLResponse(
        "<!doctype html><html><head><title>JS page</title></head><body><div id='app'></div><script>"
        "document.getElementById('app').innerHTML = '<main><h1>Rendered by JavaScript</h1><p>"
        + FILLER + "</p><a href=\"/js-only-link\">JS link</a></main>';</script></body></html>")


@app.get("/js-only-link")
def js_only():
    return page("JS only link", "Reachable only from the JavaScript-rendered page.", [])


@app.get("/protected")
def protected(request: Request):
    if request.headers.get("x-vercel-protection-bypass") != SECRET:
        return HTMLResponse("<html><head><title>Authentication required</title></head><body>401</body></html>",
                            status_code=401)
    return page("Protected", "Behind deployment protection.", [])


@app.get("/seen-headers")
def seen_headers():
    return JSONResponse(SEEN)
