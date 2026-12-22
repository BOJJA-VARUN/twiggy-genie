"""Exercise gateway forwarding, auth, isolation from cookies and bounded requests."""
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.testclient import TestClient
from unittest.mock import patch
from web import mcp_gateway as gateway

internal = FastAPI()
@internal.api_route("/mcp", methods=["GET","POST","DELETE"])
async def mcp(request: Request):
    assert request.headers.get("cookie") is None
    assert request.headers.get("host") == "127.0.0.1:8001"
    if request.headers.get("authorization") != "Bearer demo-token":
        return JSONResponse({"error":"invalid_token"}, 401,
                            headers={"WWW-Authenticate":"Bearer"})
    assert request.headers["mcp-protocol-version"] == "2025-11-25"
    return JSONResponse(await request.json(), headers={"Mcp-Session-Id":"demo-session"})

@internal.post("/api/eval/token")
async def token(request: Request):
    assert request.headers.get("authorization") is None
    assert request.headers.get("cookie") is None
    return {"token":"demo-token", "profile":await request.json()}

@internal.get("/.well-known/oauth-protected-resource/mcp")
def metadata():
    return {"resource":"https://example.com/mcp"}

app=FastAPI()
app.include_router(gateway.router)
real=httpx.AsyncClient
with patch.object(gateway.httpx,"AsyncClient",side_effect=lambda **kw: real(transport=httpx.ASGITransport(app=internal),**kw)):
    with TestClient(app) as c:
        assert c.post("/mcp",json={}).status_code==401
        assert c.post("/mcp",json={},headers={"Authorization":"Bearer bad"}).status_code==401
        assert c.post("/mcp",json={},headers={"Origin":"https://untrusted.invalid"}).status_code==403
        assert c.get("/mcp",headers={"Origin":"https://untrusted.invalid"}).status_code==403
        assert c.post("/mcp",content=b"x"*(gateway.MAX_MCP_BYTES+1)).status_code==413
        c.cookies.set("twiggy_session","private-browser-cookie")
        result=c.post("/api/eval/token",json={"city":"Bengaluru"},headers={"Authorization":"Bearer bad"})
        assert result.json()["token"]=="demo-token" and result.headers["cache-control"]=="no-store"
        headers={"Authorization":"Bearer demo-token","Mcp-Protocol-Version":"2025-11-25"}
        result=c.post("/mcp",json={"jsonrpc":"2.0","method":"tools/list","id":1},headers=headers)
        assert result.json()["method"]=="tools/list" and result.headers["mcp-session-id"]=="demo-session"
        assert c.get("/.well-known/oauth-protected-resource/mcp").status_code==200
print("PASS: fixed-target proxy, bearer and protocol headers, no cookie forwarding, origin rejection, body limit, token and metadata endpoints")
