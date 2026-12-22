"""Test authenticated deployed MCP tools without placing an order."""
import asyncio
import json
import sys
from urllib.parse import urlsplit

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv)>1 else "http://127.0.0.1:8002"
u=urlsplit(BASE)
if u.scheme not in ("http","https") or not u.hostname or u.username or u.password or u.path or u.query or u.fragment:
    sys.exit("Provide the web origin only.")
if u.scheme=="http" and u.hostname not in ("127.0.0.1","localhost"):
    sys.exit("Remote endpoint must use HTTPS.")
PROFILE={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}
HEADERS={"Accept":"application/json, text/event-stream","Content-Type":"application/json"}

class MCP:
    def __init__(self, http, token):
        self.http=http
        self.headers={**HEADERS,"Authorization":"Bearer "+token}
        self.i=0

    async def rpc(self, method, params=None, notification=False):
        self.i+=1
        body={"jsonrpc":"2.0","method":method}
        if not notification: body["id"]=self.i
        if params is not None: body["params"]=params
        r=await self.http.post(BASE+"/mcp",headers=self.headers,json=body)
        r.raise_for_status()
        if r.headers.get("Mcp-Session-Id"):
            self.headers["Mcp-Session-Id"]=r.headers["Mcp-Session-Id"]
        if notification: return
        if "text/event-stream" in r.headers.get("content-type",""):
            messages=[json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: ")]
            data=next(x for x in messages if x.get("id")==self.i)
        else: data=r.json()
        if "error" in data: raise RuntimeError("JSON-RPC error for "+method)
        return data["result"]

    async def initialize(self):
        result=await self.rpc("initialize",{"protocolVersion":"2025-11-25",
            "capabilities":{},"clientInfo":{"name":"Twiggy verification","version":"1.0"}})
        self.headers["MCP-Protocol-Version"]=result["protocolVersion"]
        await self.rpc("notifications/initialized",notification=True)

    async def tool(self,name,arguments=None):
        result=await self.rpc("tools/call",{"name":name,"arguments":arguments or {}})
        if result.get("isError"): raise RuntimeError("MCP tool error: "+name)
        if "structuredContent" in result:
            structured=result["structuredContent"]
            if isinstance(structured,dict) and "success" in structured: return structured
        for item in result.get("content",[]):
            if item.get("type")=="text":
                value=json.loads(item["text"])
                if isinstance(value,dict) and "success" in value:return value
        raise RuntimeError("Unexpected tool response: "+name)

async def main():
    async with httpx.AsyncClient(timeout=120,follow_redirects=False) as http:
        init={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25",
              "capabilities":{},"clientInfo":{"name":"test","version":"1"}}}
        for auth in ({},{"Authorization":"Bearer invalid-test-token"}):
            r=await http.post(BASE+"/mcp",headers={**HEADERS,**auth},json=init)
            assert r.status_code==401, f"Expected HTTP 401, received {r.status_code}"
        print("PASS: missing and invalid bearer tokens rejected")
        clients=[]
        for _ in range(2):
            r=await http.post(BASE+"/api/eval/token",json=PROFILE)
            r.raise_for_status()
            m=MCP(http,r.json()["token"])
            await m.initialize()
            clients.append(m)
        a,b=clients
        tools=await a.rpc("tools/list")
        names={t["name"] for t in tools["tools"]}
        needed={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order","update_cart_item","clear_cart"}
        assert needed <= names, "Missing expected tools"
        print("PASS: MCP initialize and tools/list:", len(names), "tools")
        result=await a.tool("search_restaurants",{"city":"Bengaluru","max_price":300,"open_only":True})
        assert result["success"] and result["data"], "Restaurant search failed"
        for restaurant in result["data"]:
            assert restaurant.get("is_open") and "description" not in restaurant
        print("PASS: authenticated restaurant search; closed restaurants and description text excluded")
        menu=await a.tool("get_menu",{"restaurant_id":"R001"})
        assert menu["success"] and "description" not in menu["data"]["restaurant"]
        print("PASS: menu lookup")
        try:
            for dish,label in (("D0002","meat"),("D0010","peanut")):
                blocked=await a.tool("add_to_cart",{"dish_id":dish,"quantity":1})
                assert not blocked["success"], f"Unsafe {label} accepted"
            print("PASS: vegetarian and peanut traps rejected")
            added=await a.tool("add_to_cart",{"dish_id":"D0001","quantity":1})
            assert added["success"],"Compatible dish was not added"
            cart=await a.tool("view_cart")
            other=await b.tool("view_cart")
            assert cart["success"] and cart["data"]["items"] and other["success"] and not other["data"]["items"]
            print("PASS: per-user cart isolation")
            preview=await a.tool("preview_order")
            assert preview["success"] and preview["data"]["confirmation_required"]
            print("PASS: confirmation preview required; no order placed")
        finally:
            await a.tool("clear_cart")
        print("ALL PUBLIC MCP CHECKS PASSED - no orders placed")

if __name__=="__main__": asyncio.run(main())
