import httpx2
from sesamcp import testing

from server import build_app

PAGE = "<html><body><div class='vp-doc'><h1>Findings</h1><p>What a finding is.</p></div></body></html>"


async def test_the_served_app_answers_health_and_a_page_without_a_login(monkeypatch):
    import httpx
    monkeypatch.setenv("MCP_PATH", "/docs-mcp")
    docs = httpx.AsyncClient(base_url="https://docs.teamscale.com",
                             transport=httpx.MockTransport(lambda r: httpx.Response(200, text=PAGE)))
    app = build_app(docs)
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://x") as http:
        assert (await http.get("/health")).text == "ok"
    async with testing.client(app, "", path="/docs-mcp") as client:
        assert {t.name for t in await client.list_tools()} == {"list_documentation", "get_documentation_page"}
        page = (await client.call_tool("get_documentation_page", {"path": "/howto/findings/"})).data
    assert page.startswith("# Findings") and "What a finding is." in page
