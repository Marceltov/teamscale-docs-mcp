import os
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from fastmcp import FastMCP
from markdownify import markdownify
from sesamcp import server

DOCS_BASE_URL_ENV = "DOCS_BASE_URL"
DEFAULT_DOCS_BASE_URL = "https://docs.teamscale.com"

SITEMAP_PATH = "/sitemap.xml"


async def fetch_sitemap_urls(client: httpx.AsyncClient) -> list[str]:
    """Fetch the docs sitemap and return every <loc> URL."""
    response = await client.get(SITEMAP_PATH)
    response.raise_for_status()
    root = ET.fromstring(response.text)
    # Match <loc> regardless of the sitemap namespace prefix.
    return [
        el.text.strip()
        for el in root.iter()
        if el.tag.endswith("loc") and el.text and el.text.strip()
    ]


def _humanize(slug: str) -> str:
    text = slug.replace("-", " ").replace("_", " ").strip()
    return text[:1].upper() + text[1:] if text else text


def parse_catalog(urls: list[str], section: str | None = None) -> list[dict]:
    """Turn sitemap URLs into catalog entries, optionally filtered by section."""
    entries: list[dict] = []
    for url in urls:
        path = urlsplit(url).path.strip("/")
        if not path:
            continue
        segments = path.split("/")
        page_section = segments[0]
        if section and page_section != section:
            continue
        entries.append({
            "path": f"/{path}/",
            "section": page_section,
            "title": _humanize(segments[-1] or segments[0]),
        })
    return entries


async def catalog(client: httpx.AsyncClient, section: str | None = None) -> list[dict]:
    """The page catalog: sitemap URLs parsed into entries."""
    return parse_catalog(await fetch_sitemap_urls(client), section)


def register_list_documentation(mcp: FastMCP, client: httpx.AsyncClient) -> None:
    @mcp.tool(name="list_documentation")
    async def list_documentation(section: str | None = None) -> list[dict]:
        """List Teamscale documentation pages (from the docs sitemap).

        Returns entries of {path, section, title}. There are ~335 pages, so pass
        a `section` to narrow: one of howto, reference, tutorial, introduction,
        getting-started, troubleshooting, glossary, terms, changelog, goto.
        Use `get_documentation_page(path)` to read a page.
        """
        return await catalog(client, section)


MAX_PAGE_CHARS = 50_000

# The VitePress rendered content lives in `.vp-doc`; try progressively broader
# fallbacks. Non-content chrome is removed before conversion.
_CONTENT_SELECTORS = (".vp-doc", ".content-body", "main")
_CHROME_SELECTORS = (
    "nav", "aside", "footer",
    ".VPDocAside", ".VPDocFooter", ".pager", ".prev-next", ".edit-info",
)


def normalize_page_url(path_or_url: str, base_url: str) -> str:
    """Return an absolute page URL for a site-relative path or a full URL."""
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    return f"{base_url.rstrip('/')}/{path_or_url.lstrip('/')}"


def extract_page(html: str) -> tuple[str, str]:
    """Extract (title, Markdown) from a VitePress documentation page."""
    soup = BeautifulSoup(html, "html.parser")
    node = None
    for selector in _CONTENT_SELECTORS:
        node = soup.select_one(selector)
        if node is not None:
            break
    if node is None:
        node = soup.body or soup
    for chrome in _CHROME_SELECTORS:
        for element in node.select(chrome):
            element.decompose()
    heading = node.find(["h1", "h2"])
    if heading:
        title = heading.get_text(strip=True)
    elif soup.title:
        title = soup.title.get_text(strip=True)
    else:
        title = ""
    markdown = markdownify(str(node), heading_style="ATX").strip()
    return title, markdown


async def render_page(
    client: httpx.AsyncClient,
    path: str,
    base_url: str,
    max_chars: int = MAX_PAGE_CHARS,
) -> str:
    """Fetch a documentation page and return it as titled Markdown, truncated."""
    url = normalize_page_url(path, base_url)
    response = await client.get(url)
    response.raise_for_status()
    title, markdown = extract_page(response.text)
    header = f"# {title}\n\n<{url}>\n\n" if title else f"<{url}>\n\n"
    out = header + markdown
    if len(out) > max_chars:
        out = out[:max_chars].rstrip() + "\n\n[truncated]"
    return out


def register_get_documentation_page(
    mcp: FastMCP, client: httpx.AsyncClient, base_url: str
) -> None:
    @mcp.tool(name="get_documentation_page")
    async def get_documentation_page(path: str) -> str:
        """Fetch a Teamscale documentation page as Markdown.

        `path` is a page path from `list_documentation` (e.g.
        "/howto/setup/pre-commit-analysis/") or a full docs.teamscale.com URL.
        Returns the page's Markdown, prefixed with its title and canonical URL.
        """
        return await render_page(client, path, base_url)


def build_server(client: httpx.AsyncClient | None = None) -> FastMCP:
    """Build the docs MCP server. `client` is injectable for testing; in
    production it targets DOCS_BASE_URL. The docs are public, so no auth."""
    base_url = os.environ.get(DOCS_BASE_URL_ENV, DEFAULT_DOCS_BASE_URL).rstrip("/")
    if client is None:
        client = httpx.AsyncClient(base_url=base_url, timeout=30, follow_redirects=True)
    mcp = FastMCP(name="Teamscale Docs MCP")
    server.register_routes(mcp)
    register_list_documentation(mcp, client)
    register_get_documentation_page(mcp, client, base_url)
    return mcp


def build_app(client: httpx.AsyncClient | None = None):
    """The app production serves: Sesamcp's, open, since the docs are public."""
    return server.app_from_env(build_server(client), "open")


def main():
    server.run(build_app())


if __name__ == "__main__":
    main()
