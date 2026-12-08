import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

# Same chunking as BridgeBot's _chunk_text (backend/server.py), so the preview shows its search parts.
KB_CHUNK_CHARS = 900
KB_CHUNK_OVERLAP = 150
KB_MAX_CHUNKS = 2000
KB_MAX_TEXT_CHARS = 1_500_000
KB_EXPORT_PART_CHARS = 8000

_STRIP_TAGS = ["script", "style", "nav", "footer", "header", "aside", "noscript", "template", "svg", "iframe"]


@dataclass
class Extracted:
    title: str
    text: str
    links: list = field(default_factory=list)


def extract(html: str, base_url: str) -> Extracted:
    soup = BeautifulSoup(html, "html.parser")
    base_tag = soup.find("base", href=True)
    base = base_tag["href"] if base_tag else base_url
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href and not href.lower().startswith(("mailto:", "tel:", "javascript:", "data:", "#")):
            links.append((base, href))
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    if not title:
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else ""
    for tag in soup(_STRIP_TAGS):
        tag.decompose()
    body = soup.body or soup
    text = _text(body)
    main = soup.find("main") or soup.find("article")
    if main is not None:
        main_text = _text(main)
        if len(main_text) >= 200:
            text = main_text
    return Extracted(title=re.sub(r"\s+", " ", title)[:300], text=text[:KB_MAX_TEXT_CHARS], links=links)


def _text(node) -> str:
    text = node.get_text(separator="\n", strip=True)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chunk_text(text: str) -> list[str]:
    out: list[str] = []
    pos, n = 0, len(text)
    while pos < n and len(out) < KB_MAX_CHUNKS:
        end = min(n, pos + KB_CHUNK_CHARS)
        if end < n:
            window = text[pos:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
            if cut > KB_CHUNK_CHARS // 2:
                end = pos + cut + 1
        piece = text[pos:end].strip()
        if piece:
            out.append(piece)
        if end >= n:
            break
        pos = max(end - KB_CHUNK_OVERLAP, pos + 1)
    return out


def export_parts(text: str) -> list[str]:
    """BridgeBot's _kb_export_parts: exact slices, cut after whitespace, so import joins them losslessly."""
    parts, pos, n = [], 0, len(text)
    while n - pos > KB_EXPORT_PART_CHARS:
        window = text[pos:pos + KB_EXPORT_PART_CHARS]
        floor = KB_EXPORT_PART_CHARS // 2
        cut = next((i + len(sep) for sep in ("\n\n", "\n", " ") if (i := window.rfind(sep, floor)) > 0),
                   KB_EXPORT_PART_CHARS)
        parts.append(text[pos:pos + cut])
        pos += cut
    parts.append(text[pos:])
    return parts
