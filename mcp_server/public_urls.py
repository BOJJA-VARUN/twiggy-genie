"""External resource metadata and internal connectivity have different URLs."""
import os
from urllib.parse import urlsplit

public = (os.getenv("TWIGGY_PUBLIC_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
if public:
    parsed = urlsplit(public)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("TWIGGY_PUBLIC_ORIGIN must be an HTTPS origin, without a path.")
MCP_RESOURCE_URL = public + "/mcp" if public else "http://127.0.0.1:8001/mcp"
MCP_ISSUER_URL = public or "http://127.0.0.1:8000"
