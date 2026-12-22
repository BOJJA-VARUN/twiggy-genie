
import os
import httpx

from mcp.server.auth.middleware.auth_context import get_access_token

COMMERCE_API_URL = os.getenv(
    "COMMERCE_API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")


async def commerce_request(
    method: str,
    path: str,
    params: dict | None = None,
    data: dict | None = None
):
    access_token = get_access_token()

    if access_token is None:
        return {
            "success": False,
            "status_code": 401,
            "error": "Authentication required"
        }

    headers = {
        "Authorization": f"Bearer {access_token.token}"
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.request(
                method=method,
                url=f"{COMMERCE_API_URL}{path}",
                headers=headers,
                params=params,
                json=data
            )

        try:
            result = response.json()
        except ValueError:
            result = {"detail": "Invalid Commerce API response"}

        if not response.is_success:
            return {
                "success": False,
                "status_code": response.status_code,
                "error": result.get("detail", "Request failed")
                if isinstance(result, dict)
                else "Request failed"
            }

        return {
            "success": True,
            "status_code": response.status_code,
            "data": result
        }

    except httpx.TimeoutException:
        return {
            "success": False,
            "error": "Commerce API request timed out"
        }

    except httpx.RequestError:
        return {
            "success": False,
            "error": "Commerce API is unavailable"
        }
