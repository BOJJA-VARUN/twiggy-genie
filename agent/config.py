
import os
from dotenv import load_dotenv

load_dotenv()

AGENT_MODE = os.getenv(
    "AGENT_MODE", "mock"
).strip().lower()

OPENAI_API_KEY = os.getenv(
    "OPENAI_API_KEY", ""
)

OPENAI_MODEL = os.getenv(
    "OPENAI_MODEL", "gpt-6-luna"
)

COMMERCE_API_URL = os.getenv(
    "COMMERCE_API_URL",
    "http://127.0.0.1:8000"
)

MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    "http://127.0.0.1:8001/mcp"
)

MAX_TOOL_CALLS = int(
    os.getenv("AGENT_MAX_TOOL_CALLS", "12")
)

HIGH_VALUE_ORDER_THRESHOLD = 2000

CONFIRMATION_EXPIRY_SECONDS = 300

SUPPORTED_CITIES = [
    "Bengaluru",
    "Hyderabad",
    "Mumbai",
    "Delhi",
    "Chennai",
    "Pune"
]

SUPPORTED_DIETS = [
    "veg",
    "jain",
    "eggetarian",
    "nonveg"
]

if AGENT_MODE not in ("mock", "openai"):
    raise ValueError("Invalid AGENT_MODE")

if AGENT_MODE == "openai" and not OPENAI_API_KEY:
    raise ValueError("OpenAI API key is required")
