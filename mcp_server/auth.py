import httpx

from mcp.server.auth.provider import AccessToken

COMMERCE_API_URL = "http://127.0.0.1:8000"
from mcp_server.public_urls import MCP_RESOURCE_URL


class TwiggyTokenVerifier:

    async def verify_token(
        self, token: str
    ) -> AccessToken | None:

        try:
            async with httpx.AsyncClient(
                timeout=10.0
            ) as client:

                response = await client.get(
                    f"{COMMERCE_API_URL}/api/profile",
                    headers={
                        "Authorization": f"Bearer {token}"
                    }
                )

            if response.status_code != 200:
                return None

            profile = response.json()

            return AccessToken(
                token=token,
                client_id=profile["user_id"],
                subject=profile["user_id"],
                scopes=["twiggy"],
                resource=MCP_RESOURCE_URL
            )

        except (httpx.HTTPError, ValueError, KeyError):
            return None
