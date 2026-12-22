"""Twiggy Genie local demo UI. Run with one Uvicorn worker."""
import asyncio
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# This public-facing demo is explicitly mock mode, never paid API calls.
os.environ["AGENT_MODE"] = "mock"
from agent.config import COMMERCE_API_URL
from agent.conversation import GenieConversation
from web.contact_service import order_contacts, contact_status_reply

STATIC = Path(__file__).parent / "static"
COOKIE = "twiggy_session"
TTL = 8 * 3600
MAX_SESSIONS = 500
app = FastAPI(title="Twiggy Genie Web")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

City = Literal["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"]
Diet = Literal["veg","nonveg","jain","eggetarian"]
Allergen = Literal["peanut","tree_nut","dairy","egg","gluten","soy","shellfish"]


class Profile(BaseModel):
    city: City = "Bengaluru"
    diet: Diet = "veg"
    allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    budget: int = Field(default=500, ge=1, le=100000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ContactRequest(BaseModel):
    role: Literal["restaurant", "delivery_partner"]
    order_id: str = Field(pattern=r"^ORD-[A-F0-9]{16}$")
    message: str = Field(min_length=1, max_length=500)


class WebConversation(GenieConversation):
    events = None

    async def call_tool(self, name, arguments=None):
        if self.events is not None:
            await self.events.put({"type":"tool", "name":name, "status":"running"})
        try:
            result = await super().call_tool(name, arguments)
        except Exception:
            if self.events is not None:
                await self.events.put({"type":"tool", "name":name, "status":"error"})
            raise
        if self.events is not None:
            await self.events.put({"type":"tool", "name":name,
                                   "status":"done" if result.get("success") else "error"})
        return result

    async def search_food(self, message):
        if self.events is not None:
            await self.events.put({"type":"phase", "message":"Searching the catalog and checking customer preferences…"})
        return await super().search_food(message)


@dataclass
class Session:
    profile: dict
    genie: WebConversation
    expires: float = field(default_factory=lambda: time.monotonic()+TTL)
    busy: bool = False


sessions: dict[str, Session] = {}
background_tasks = set()


def current(request: Request):
    key = request.cookies.get(COOKIE)
    session = sessions.get(key)
    if not session or session.expires < time.monotonic():
        raise HTTPException(401, "Start a demo session first.")
    session.expires = time.monotonic() + TTL
    return session


def purge():
    now = time.monotonic()
    for key in list(sessions):
        if not sessions[key].busy and sessions[key].expires < now:
            sessions.pop(key, None)


@app.middleware("http")
async def same_origin(request: Request, call_next):
    # Browser requests changing state must be same-origin.
    origin = request.headers.get("origin")
    if request.method in ("POST","PUT","DELETE") and origin:
        from urllib.parse import urlsplit
        # Direct Render requests remain same-origin. A static Vercel frontend
        # is enabled only through the exact allowlisted HTTPS origin.
        allowed = {x.strip().rstrip("/") for x in os.getenv("TWIGGY_ALLOWED_ORIGINS", "").split(",") if x.strip()}
        parsed = urlsplit(origin)
        direct = parsed.scheme in ("http", "https") and parsed.netloc.casefold() == request.headers.get("host","").casefold() and not parsed.path and not parsed.query and not parsed.fragment
        if not direct and origin.rstrip("/") not in allowed:
            return Response("Origin not allowed", status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
async def health():
    return {"status":"healthy", "mode":"mock"}


@app.post("/api/session")
async def start(profile: Profile, request: Request, response: Response):
    purge()
    old = request.cookies.get(COOKIE)
    if old in sessions and sessions[old].busy:
        raise HTTPException(409, "Wait for the current chat to finish.")
    if len(sessions) >= MAX_SESSIONS and old not in sessions:
        raise HTTPException(503, "Demo capacity reached. Try later.")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.post(f"{COMMERCE_API_URL}/api/eval/token", json=profile.model_dump())
            res.raise_for_status()
            token = res.json()["token"]
    except (httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(503, "Commerce API unavailable. Check port 8000.")
    key = secrets.token_urlsafe(32)
    sessions[key] = Session(profile.model_dump(), WebConversation(token))
    if old and old != key:
        sessions.pop(old, None)
    response.set_cookie(COOKIE, key, httponly=True, samesite="strict",
                        secure=os.getenv("TWIGGY_SECURE_COOKIE")=="1",
                        max_age=TTL, path="/")
    return {"profile":profile.model_dump(), "history":[]}


@app.get("/api/session")
async def session_info(request: Request):
    s = current(request)
    return {"profile":s.profile, "history":s.genie.history[-100:],
            "confirmation_pending":s.genie.guard.is_active()}


async def snapshot(s: Session):
    cart = await s.genie.mcp.call_tool("view_cart")
    if not cart.get("success"):
        raise HTTPException(502, "Cart is temporarily unavailable.")
    order = None
    if s.genie.last_order_id:
        tracking = await s.genie.mcp.call_tool("track_order", {"order_id":s.genie.last_order_id})
        if tracking.get("success"):
            order = tracking["data"]
    return {"cart":cart["data"], "order":order, "contacts":order_contacts(order),
            "confirmation_pending":s.genie.guard.is_active()}


@app.get("/api/state")
async def state(request: Request):
    s = current(request)
    return await snapshot(s)



@app.post("/api/contact")
async def contact(body: ContactRequest, request: Request):
    """Simulate a contact message for the session's own latest order."""
    s = current(request)
    if body.order_id != s.genie.last_order_id:
        raise HTTPException(404, "Order not found.")
    if not body.message.strip():
        raise HTTPException(422, "Enter a message.")
    tracking = await s.genie.mcp.call_tool("track_order", {"order_id":body.order_id})
    if not tracking.get("success"):
        raise HTTPException(404, "Order not found.")
    order = tracking["data"]
    record = next((c for c in order_contacts(order) if c["role"] == body.role), None)
    if not record or not record["available"]:
        raise HTTPException(409, "This simulated contact is not currently available.")
    return {"simulated":True, "sent_to_real_person":False,
            "contact":record,
            "reply":contact_status_reply(order, body.role)}



def line(event):
    return json.dumps(event, ensure_ascii=False) + "\n"


@app.post("/api/chat")
async def chat(body: ChatRequest, request: Request):
    s = current(request)
    message = body.message.strip()
    if not message:
        raise HTTPException(422, "Enter a message.")
    if s.busy:
        raise HTTPException(409, "A message is already being processed.")
    s.busy = True
    queue = asyncio.Queue()

    async def run():
        s.genie.events = queue
        try:
            result = await s.genie.chat(message)
            # Existing mock agent returns a completed answer, not model tokens.
            await queue.put({"type":"reply", "message":result["message"],
                             "data":result.get("data"),
                             "confirmation_pending":result.get("confirmation_pending", False)})
            try:
                await queue.put({"type":"state", **await snapshot(s)})
            except Exception:
                await queue.put({"type":"notice", "message":"Cart refresh failed. Try refreshing shortly."})
        except Exception:
            await queue.put({"type":"error", "message":"The request could not be completed. Check the services and refresh the cart before retrying."})
        finally:
            s.genie.events = None
            s.busy = False
            await queue.put(None)

    task = asyncio.create_task(run())
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)
    # Keep the task running if the client disconnects: an order request may
    # already have reached the Commerce API. The next read reconciles state.
    async def stream():
        yield line({"type":"phase","message":"Genie is working…"})
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=10)
            except asyncio.TimeoutError:
                yield line({"type":"heartbeat"})
                continue
            if event is None:
                break
            yield line(event)
    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"X-Accel-Buffering":"no"})
