# Public MCP endpoint

After deployment, set `TWIGGY_PUBLIC_ORIGIN` to the HTTPS origin of the Render web service (no trailing slash, no path). Render's built-in `RENDER_EXTERNAL_URL` is also recognized. This changes the advertised resource metadata but not internal MCP/Commerce connection addresses.

- MCP transport: `https://twiggy-genie-b40c.onrender.com/mcp` (Streamable HTTP, stateless JSON responses)
- Evaluation token: `POST https://twiggy-genie-b40c.onrender.com/api/eval/token`
- Protected-resource metadata: `https://twiggy-genie-b40c.onrender.com/.well-known/oauth-protected-resource/mcp`

The token endpoint creates a new isolated demo identity. Example JSON:

```json
{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}
```

Use the returned token as an Authorization: Bearer header in a compatible MCP client. Do not publish tokens or put them in URL query strings. The demo uses pre-issued bearer tokens, not a complete OAuth authorization server. The gateway does not bypass upstream authentication or duplicate commerce logic. Token creation is rate-limited to 120 requests per minute globally on the single web worker; request bodies are bounded. Web-origin checks are retained; desktop MCP clients should send no Origin or an explicitly allowed origin.

To verify with actual HTTP JSON-RPC requests (no orders placed):

```powershell
python verify_public_mcp.py http://127.0.0.1:8002
python verify_public_mcp.py https://twiggy-genie-b40c.onrender.com
```

The verification checks missing/invalid tokens, MCP initialization, tool discovery, restaurant/menu reads, diet and allergen rejection, cart isolation, and a fresh confirmation preview. Temporary test cart items are cleared. Demo users/confirmation rows may remain in the database. 

Gateway routing has been tested against a stub upstream; deployment testing with the project's actual MCP SDK 2.4 is required. Free Render cold starts and ephemeral data limitations remain.
