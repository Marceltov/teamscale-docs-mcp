import httpx
import pytest

from server import OutsideDocs, extract_page, fetch, normalize_page_url, render_page

PAGE_HTML = """
<!DOCTYPE html><html><head><title>Doc | Teamscale</title></head><body>
<nav class="VPNav">navbar junk</nav>
<div class="VPDoc">
  <div class="content-container"><main class="main"><div class="content"><div class="content-body">
    <div class="vp-doc">
      <h1>Pre-commit analysis</h1>
      <p>Run analysis <a href="/reference/">before commit</a>.</p>
      <pre><code>teamscale precommit</code></pre>
      <div class="VPDocFooter"><footer>edit this page</footer></div>
    </div>
  </div></main></div>
  <aside class="VPDocAside">outline junk</aside>
</div>
<div class="pager"><a class="prev-next">next page junk</a></div>
</body></html>
"""


def test_normalize_page_url():
    base = "https://docs.teamscale.com"
    assert normalize_page_url("howto/x/", base) == "https://docs.teamscale.com/howto/x/"
    assert normalize_page_url("/howto/x/", base) == "https://docs.teamscale.com/howto/x/"
    full = "https://docs.teamscale.com/howto/x/"
    assert normalize_page_url(full, base) == full


def test_extract_page_returns_title_and_clean_markdown():
    title, markdown = extract_page(PAGE_HTML)
    assert title == "Pre-commit analysis"
    assert "Pre-commit analysis" in markdown
    assert "teamscale precommit" in markdown       # code preserved
    assert "before commit" in markdown             # link text preserved
    assert "outline junk" not in markdown          # aside stripped
    assert "next page junk" not in markdown        # pager stripped
    assert "edit this page" not in markdown        # footer stripped
    assert "navbar junk" not in markdown           # nav stripped


async def test_render_page_formats_and_caps():
    def handler(request):
        return httpx.Response(200, text=PAGE_HTML)
    client = httpx.AsyncClient(
        base_url="https://docs.teamscale.com",
        transport=httpx.MockTransport(handler),
    )
    out = await render_page(client, "howto/pre-commit/", "https://docs.teamscale.com")
    assert out.startswith("# Pre-commit analysis")
    assert "<https://docs.teamscale.com/howto/pre-commit/>" in out

    capped = await render_page(
        client, "howto/pre-commit/", "https://docs.teamscale.com", max_chars=40
    )
    assert capped.endswith("[truncated]")
    assert len(capped) <= 40 + len("\n\n[truncated]")


LOCAL = "http://teamscale:8080/documentation"


def test_full_urls_are_read_below_the_base():
    page = f"{LOCAL}/howto/x/"
    assert normalize_page_url("https://docs.teamscale.com/howto/x/", LOCAL) == page
    assert normalize_page_url(page, LOCAL) == page
    assert normalize_page_url("/howto/x/?a=1#b", LOCAL) == page


@pytest.mark.parametrize("address", [
    "http://192.168.0.1/",
    "http://localhost:8080/documentation/x/",
    "HTTP://192.168.0.1/",
    "//192.168.0.1/",
    "file:///etc/passwd",
    "http://teamscale:8080/",
    "http://teamscale:8080/api/projects",
    "http://teamscale:8080/documentation-other/",
    "http://teamscale:8081/documentation/x/",
    "http://teamscale:8080@192.168.0.1/documentation/",
    "http://docs.teamscale.com:8080/x/",
    "http://docs.teamscale.com.example.org/x/",
    "http://[::1/",
    "http://teamscale:99999/documentation/",
    "../api/projects",
    "/howto/../../api/projects",
    "/%2e%2e/api/projects",
    "/%252e%252e/api/projects",
    "/..%2fapi/projects",
    "/..\\api/projects",
    "http://teamscale:8080/documentation/../api/projects",
])
def test_addresses_outside_the_docs_are_refused(address):
    with pytest.raises(OutsideDocs):
        normalize_page_url(address, LOCAL)


async def _fetch_redirecting(location):
    asked = []

    def handler(request):
        asked.append(str(request.url))
        if len(asked) == 1:
            return httpx.Response(302, headers={"location": location})
        return httpx.Response(200, text=PAGE_HTML)

    # Even a client that follows redirects by itself does not.
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=True
    )
    response = await fetch(client, f"{LOCAL}/x", LOCAL)
    return response, asked


async def test_redirect_below_the_docs_is_followed():
    response, asked = await _fetch_redirecting("/documentation/x/")
    assert response.status_code == 200
    assert asked == [f"{LOCAL}/x", f"{LOCAL}/x/"]


@pytest.mark.parametrize("location", [
    "http://192.168.0.1/",
    "//192.168.0.1/",
    "/login",
    "/documentation/../api/projects",
    "https://docs.teamscale.com/x/",
])
async def test_redirect_out_of_the_docs_is_refused(location):
    with pytest.raises(OutsideDocs):
        await _fetch_redirecting(location)


async def test_redirects_end():
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(302, headers={"location": "/documentation/x"})
    ))
    with pytest.raises(OutsideDocs):
        await fetch(client, f"{LOCAL}/x", LOCAL)
