# Teamscale Docs MCP

[Teamscale](https://teamscale.com)'s documentation as two MCP tools, behind a sign-in. There is no code here: Teamscale serves its documentation as Markdown, and [SesaMCP](https://sesamcp.marceltov.de/) makes the tools from a config.

| Tool | Reads |
| --- | --- |
| `list_documentation` | the table of contents (`llms.txt`), every page with its title and path |
| `get_documentation_page` | one page as Markdown |

Its companion [teamscale-mcp](https://github.com/Marceltov/teamscale-mcp) serves Teamscale's REST API.

## Run it

Needs Docker, an address with HTTPS in front, and an OpenID Connect provider (Authentik, Keycloak, …).

1. `cp .env.example .env` and fill it in.
2. `docker compose up -d`
3. Connect a client to `<MCP_BASE_URL>/mcp`:

   ```sh
   claude mcp add --transport http teamscale-docs https://teamscale-docs-mcp.example.com/mcp
   ```

Other ways to sign in, such as a code by email: [SesaMCP's configuration](https://sesamcp.marceltov.de/configuration/), in `sesamcp.yaml`.

## Coming from the image `ghcr.io/marceltov/teamscale-docs-mcp`

It gets no more updates. Use the compose file here instead. What changes: the path is `/mcp` instead of `/docs-mcp`, clients sign in, and `list_documentation` takes no `section`. An instance must be recent enough to serve `<documentation>/llms.txt`.
