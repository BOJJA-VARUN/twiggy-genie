
import os
import json
import uuid
import httpx
from dotenv import load_dotenv

load_dotenv()

MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    "http://127.0.0.1:8001/mcp"
)


class TwiggyMCPClient:

    def __init__(self, token: str):
        self.url = MCP_SERVER_URL

        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25"
        }

    async def request(self, method, params=None):

        payload = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": method
        }

        if params is not None:
            payload["params"] = params

        async with httpx.AsyncClient(timeout=30) as client:

            response = await client.post(
                self.url,
                headers=self.headers,
                json=payload
            )

            response.raise_for_status()

            content_type = response.headers.get(
                "content-type", ""
            )

            if "text/event-stream" in content_type:
                result = None

                for line in response.text.splitlines():
                    if line.startswith("data:"):
                        event = json.loads(line[5:].strip())

                        if event.get("id") == payload["id"]:
                            result = event
                            break

                if result is None:
                    raise RuntimeError(
                        "No matching MCP response received"
                    )

            else:
                result = response.json()

            if "error" in result:
                raise RuntimeError(
                    result["error"].get(
                        "message", "MCP request failed"
                    )
                )

            return result.get("result", {})

    async def list_tools(self):

        result = await self.request("tools/list")

        return result.get("tools", [])

    async def call_tool(self, name, arguments=None):

        result = await self.request(
            "tools/call",
            {
                "name": name,
                "arguments": arguments or {}
            }
        )

        if result.get("isError"):
            return {
                "success": False,
                "error": result.get("content", [])
            }

        content = result.get("content", [])

        for item in content:
            if item.get("type") == "text":
                try:
                    return json.loads(item["text"])
                except json.JSONDecodeError:
                    return {
                        "success": True,
                        "data": item["text"]
                    }

        return result
