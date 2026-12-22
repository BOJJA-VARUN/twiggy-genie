"""Twiggy Genie local demo UI. Run with one Uvicorn worker."""
import asyncio
import json
import re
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
from agent.intent_engine import parse_intent
from web.bonus import normalize_hinglish, context_suggestions, hinglish_reply
from web.telugu import normalize_telugu, telugu_reply
from web.contact_service import order_contacts, contact_status_reply

STATIC = Path(__file__).parent / "static"
COOKIE = "twiggy_session"
TTL = 8 * 3600
MAX_SESSIONS = 500
app = FastAPI(title="Twiggy Genie Web")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
from web.mcp_gateway import router as public_mcp_router
app.include_router(public_mcp_router)

City = Literal["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"]
Diet = Literal["veg","nonveg","jain","eggetarian"]
Allergen = Literal["peanut","tree_nut","dairy","egg","gluten","soy","shellfish"]


class Profile(BaseModel):
    city: City = "Bengaluru"
    diet: Diet = "veg"
    allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    budget: int | None = Field(default=None, ge=0, le=100000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class GuestDetails(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(pattern=r"^[0-9]{10}$")
    address: str = Field(min_length=5, max_length=240)

class ContactRequest(BaseModel):
    role: Literal["restaurant", "delivery_partner"]
    order_id: str = Field(pattern=r"^ORD-[A-F0-9]{16}$")
    message: str = Field(min_length=1, max_length=500)


class WebConversation(GenieConversation):
    events = None
    guest_ready = False

    async def call_tool(self, name, arguments=None):
        if name == "place_order" and not self.guest_ready:
            return {"success":False,"error":"Add demo customer contact details before confirming."}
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
    manual_mode: bool = False
    manual_preview: dict | None = None
    manual_first_yes: bool = False
    browse_trace: list = field(default_factory=list)
    customer: dict | None = None
    order_customer: dict | None = None
    order_customer_id: str | None = None
    terminal_order: dict | None = None
    group_code: str | None = None
    group_expires: float = 0
    reply_language: str = "en"


sessions: dict[str, Session] = {}
background_tasks = set()
GROUP_TTL = 7200
groups: dict[str, str] = {}

def group_active(s):
    return bool(s.group_code and s.group_expires > time.monotonic())

def group_info(s):
    return {"code":s.group_code,"expires_in_seconds":max(0,int(s.group_expires-time.monotonic()))} if group_active(s) else None

def revoke_group(s):
    groups.pop(s.group_code, None)
    s.group_code = None
    s.group_expires = 0

def group_session(request):
    code=request.headers.get("X-Group-Code","")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}",code):
        raise HTTPException(404,"Group invitation is invalid or expired.")
    s=sessions.get(groups.get(code))
    if not s or s.expires < time.monotonic() or not group_active(s) or s.group_code!=code:
        raise HTTPException(404,"Group invitation is invalid or expired.")
    return s,code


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
            revoke_group(sessions[key])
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
    versioned_static = request.url.path == "/static/cuisine-photos-v1.webp" or (request.url.path in ("/static/style.css", "/static/app.js") and request.query_params.get("v") == "telugu-v1")
    response.headers["Cache-Control"] = "public, max-age=86400" if versioned_static else "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
async def health():
    return {"status":"healthy", "mode":"mock", "revision":"telugu-v1"}


@app.post("/api/session")
async def start(profile: Profile, request: Request, response: Response):
    purge()
    old = request.cookies.get(COOKIE)
    if old in sessions and sessions[old].busy:
        raise HTTPException(409, "Wait for the current chat to finish.")
    if len(sessions) >= MAX_SESSIONS and old not in sessions:
        raise HTTPException(503, "Demo capacity reached. Try later.")
    # Omitted budget means no customer-selected filter. Commerce still needs
    # a numeric maximum, so use its supported demo limit.
    commerce_profile = profile.model_dump()
    budget_enabled = profile.budget not in (None, 0, 100000)
    commerce_profile["budget"] = profile.budget if budget_enabled else 100000
    session_profile = {**commerce_profile, "budget_enabled": budget_enabled}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.post(f"{COMMERCE_API_URL}/api/eval/token", json=commerce_profile)
            res.raise_for_status()
            token = res.json()["token"]
    except (httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(503, "Commerce API unavailable. Check port 8000.")
    key = secrets.token_urlsafe(32)
    sessions[key] = Session(session_profile, WebConversation(token))
    if old and old != key:
        if old in sessions: revoke_group(sessions[old])
        sessions.pop(old, None)
    response.set_cookie(COOKIE, key, httponly=True, samesite="strict",
                        secure=os.getenv("TWIGGY_SECURE_COOKIE")=="1",
                        max_age=TTL, path="/")
    return {"profile":session_profile, "history":[]}


@app.get("/api/session")
async def session_info(request: Request):
    s = current(request)
    return {"profile":s.profile, "history":s.genie.history[-100:],
            "confirmation_pending":s.genie.guard.is_active(), "manual_mode":s.manual_mode, "customer":s.customer, "group":group_info(s)}


async def snapshot(s: Session):
    cart = await s.genie.mcp.call_tool("view_cart")
    if not cart.get("success"):
        raise HTTPException(502, "Cart is temporarily unavailable.")
    order = None
    if s.genie.last_order_id:
        if s.terminal_order and s.terminal_order.get("order_id")==s.genie.last_order_id:
            order = s.terminal_order
        else:
            tracking = await s.genie.mcp.call_tool("track_order", {"order_id":s.genie.last_order_id})
            if tracking.get("success"):
                order = tracking["data"]
                if order.get("status") in ("DELIVERED","CANCELLED"):
                    s.terminal_order = order
    return {"cart":cart["data"], "order":order, "contacts":order_contacts(order),
            "order_customer":s.order_customer if order and s.order_customer_id==order.get("order_id") else None,
            "confirmation_pending":s.genie.guard.is_active(), "manual_mode":s.manual_mode, "customer":s.customer, "group":group_info(s)}


@app.post("/api/customer")
async def save_customer(details: GuestDetails, request: Request):
    """Demo checkout identity, scoped to this session; no SMS or login."""
    s = current(request)
    if s.busy:
        raise HTTPException(409, "Wait for the current operation.")
    name, address = details.name.strip(), details.address.strip()
    if len(name)<2 or len(address)<5:
        raise HTTPException(422,"Enter a demo name and delivery address.")
    customer = {"name":name,"phone":details.phone,"address":address,"city":s.profile["city"]}
    if s.customer and s.customer != customer:
        invalidate_browse(s)
    s.customer = customer
    s.genie.guest_ready = True
    return {"customer":customer,"confirmation_pending":s.genie.guard.is_active()}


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
    if group_active(s):
        raise HTTPException(409,"Close group sharing before using Genie chat.")
    if s.manual_mode:
        raise HTTPException(409, "Finish or clear your Browse cart before using Genie chat.")
    message, telugu, clarification = normalize_telugu(message)
    if telugu:
        s.reply_language = "te"
    else:
        message, hinglish, clarification = normalize_hinglish(message)
        if hinglish: s.reply_language = "hi"
        elif message.lower() not in ("yes","no","confirm","reject","1","2","3","4","5"): s.reply_language = "en"
    if clarification:
        invalidate_browse(s)
        return StreamingResponse(iter([line({"type":"reply","message":clarification,"confirmation_pending":False})]),media_type="application/x-ndjson")
    if s.genie.guard.is_active() and parse_intent(message).get("intent")=="confirm" and not s.customer:
        raise HTTPException(428,"Add demo customer details, then confirm again.")
    s.busy = True
    queue = asyncio.Queue()

    async def run():
        s.genie.events = queue
        try:
            previous_order = s.genie.last_order_id
            result = await s.genie.chat(message)
            if s.genie.last_order_id and s.genie.last_order_id != previous_order and s.customer:
                s.order_customer = dict(s.customer)
                s.order_customer_id = s.genie.last_order_id
            # Existing mock agent returns a completed answer, not model tokens.
            await queue.put({"type":"reply", "message":telugu_reply(result["message"]) if s.reply_language=="te" else hinglish_reply(result["message"]) if s.reply_language=="hi" else result["message"],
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


# Restaurant-first browsing. All mutable actions use the same authenticated
# MCP tools and server-side commerce validation as the conversational UI.
from contextlib import asynccontextmanager
from agent.food_discovery import diet_allowed, normalize_allergens

class BrowseQuantity(BaseModel):
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    quantity: int = Field(ge=0, le=50)

class BrowseConfirm(BaseModel):
    confirmed: Literal[True]

async def browse_tool(s, name, args=None):
    result = await s.genie.mcp.call_tool(name, args or {})
    if s.busy:
        s.browse_trace.append({"name":name,"status":"done" if result.get("success") else "error"})
    if not result.get("success"):
        raise HTTPException(400, str(result.get("error") or "Commerce request failed.")[:300])
    return result["data"]

def safe_dish(s, d):
    return (isinstance(d.get("allergens"), list)
            and diet_allowed(d, s.profile["diet"])
            and not (normalize_allergens(d["allergens"]) &
                     normalize_allergens(s.profile["allergens"])))

def public_restaurant(r):
    return {k:r[k] for k in ("id","name","city","cuisine","rating","is_open",
                               "estimated_delivery_minutes","minimum_price","distance_km")
            if k in r}

def public_dish(d):
    return {k:d[k] for k in ("id","restaurant_id","name","veg_type","jain_friendly",
                               "price","rating","allergens","spice_level","estimated_delivery_minutes",
                               "prep_minutes") if k in d}

@app.get("/api/browse/restaurants")
async def browse_restaurants(request: Request):
    return await restaurants_for(current(request))

async def restaurants_for(s):
    budget_enabled = s.profile.get("budget_enabled", True)
    args = {"city":s.profile["city"],"open_only":True}
    if budget_enabled:
        args["max_price"] = s.profile["budget"]
    records = await browse_tool(s,"search_restaurants",args)
    results = []
    for r in records:
        if r.get("is_open") not in (True,1) or r.get("city") != s.profile["city"]:
            continue
        if budget_enabled and r.get("minimum_price") is not None and float(r["minimum_price"]) > s.profile["budget"]:
            continue
        results.append(public_restaurant(r))
    def sort_key(r):
        field = "estimated_delivery_minutes" if budget_enabled else "distance_km"
        value = r.get(field)
        if value is None:
            value = r.get("estimated_delivery_minutes")
        return float(value) if value is not None else float("inf")
    return sorted(results, key=sort_key)

@app.get("/api/browse/restaurants/{restaurant_id}")
async def browse_menu(restaurant_id: str, request: Request):
    return await menu_for(current(request), restaurant_id)

async def menu_for(s, restaurant_id):
    if not re.fullmatch(r"R[0-9]{3}", restaurant_id):
        raise HTTPException(404,"Restaurant not found.")
    result = await browse_tool(s,"get_menu",{"restaurant_id":restaurant_id})
    r = result["restaurant"]
    if r.get("city") != s.profile["city"] or r.get("is_open") not in (True,1):
        raise HTTPException(404,"Restaurant is unavailable.")
    return {"restaurant":public_restaurant(r),
            "dishes":[public_dish(d) for d in result["dishes"] if safe_dish(s,d)
                      and (not s.profile.get("budget_enabled", True) or float(d["price"]) <= s.profile["budget"])]}

@asynccontextmanager
async def browse_lock(s):
    if s.busy:
        raise HTTPException(409,"Wait for the current request to finish.")
    s.busy = True
    s.browse_trace = []
    try:
        yield
    finally:
        s.busy = False

def invalidate_browse(s):
    s.manual_preview = None
    s.manual_first_yes = False
    s.genie.guard.reset()
    s.genie.last_candidates = []
    s.genie.pending_constraints = None

@app.post("/api/browse/cart")
async def browse_cart(body: BrowseQuantity, request: Request):
    return await change_session_cart(current(request), body)

async def change_session_cart(s, body, group_code=None):
    async with browse_lock(s):
        if group_code and (not group_active(s) or s.group_code != group_code):
            raise HTTPException(404,"Group invitation is invalid or expired.")
        cart = await browse_tool(s,"view_cart")
        if cart["items"] and not s.manual_mode:
            raise HTTPException(409,"Complete or clear the cart built by Genie before adding dishes here.")
        old = next((i for i in cart["items"] if i["dish_id"]==body.dish_id),None)
        if group_code:
            quantity = (int(old["quantity"]) if old else 0)+1
            if quantity > 50: raise HTTPException(400,"Maximum quantity is 50.")
            body = BrowseQuantity(dish_id=body.dish_id,quantity=quantity)
        if body.quantity == 0 and old is None:
            return await snapshot(s)
        # Validate authoritative menu, not any client-submitted price or dietary claim.
        if body.quantity:
            rid = f"R{(int(body.dish_id[1:])-1)//25+1:03d}"
            menu = await browse_tool(s,"get_menu",{"restaurant_id":rid})
            r = menu["restaurant"]
            d = next((d for d in menu["dishes"] if d["id"]==body.dish_id),None)
            if not d or not safe_dish(s,d) or r.get("city")!=s.profile["city"] or r.get("is_open") not in (1,True):
                raise HTTPException(400,"Dish is unavailable or conflicts with your profile.")
            if any((int(i["dish_id"][1:])-1)//25 != (int(body.dish_id[1:])-1)//25 for i in cart["items"]):
                raise HTTPException(400,"Please order from one restaurant per cart. Clear your cart first.")
            projected = round(float(cart["total"])-float(old["subtotal"] if old else 0)+float(d["price"])*body.quantity,2)
            if projected > s.profile["budget"]:
                raise HTTPException(400,"This quantity exceeds your profile budget.")
        invalidate_browse(s)
        if old:
            await browse_tool(s,"update_cart_item",{"dish_id":body.dish_id,"quantity":body.quantity})
        else:
            await browse_tool(s,"add_to_cart",{"dish_id":body.dish_id,"quantity":body.quantity})
        s.manual_mode = True
        if group_code:
            # Guests need only a cart read, never tracking/contact details.
            state = {"cart":await browse_tool(s,"view_cart")}
        else:
            state = await snapshot(s)
        s.manual_mode = bool(state["cart"]["items"])
        state["manual_mode"] = s.manual_mode
        state["browse_trace"] = s.browse_trace
        return state

@app.post("/api/browse/clear")
async def browse_clear(request: Request):
    s = current(request)
    async with browse_lock(s):
        invalidate_browse(s)
        await browse_tool(s,"clear_cart")
        s.manual_mode = False
        return {**await snapshot(s),"browse_trace":s.browse_trace}

@app.post("/api/browse/preview")
async def browse_preview(request: Request):
    s = current(request)
    async with browse_lock(s):
        if group_active(s):
            raise HTTPException(409,"Close group sharing before checkout.")
        if not s.manual_mode:
            raise HTTPException(409,"Use Genie to preview its cart, or add a dish through Browse.")
        invalidate_browse(s)
        p = await browse_tool(s,"preview_order")
        if p.get("within_budget") is not True or not p.get("items"):
            raise HTTPException(400,"Cart is empty or over budget.")
        s.manual_preview = p
        return {**{k:v for k,v in p.items() if k!="confirmation_id"},"browse_trace":s.browse_trace}

@app.post("/api/browse/confirm")
async def browse_confirm(body: BrowseConfirm, request: Request):
    s = current(request)
    async with browse_lock(s):
        if group_active(s):
            raise HTTPException(409,"Close group sharing before checkout.")
        p = s.manual_preview
        if not s.manual_mode or not p:
            raise HTTPException(409,"Preview the order first.")
        if not s.customer:
            raise HTTPException(428,"Add demo customer details before confirming.")
        high = p.get("extra_confirmation_required") or float(p["total"]) > 2000
        if high and not s.manual_first_yes:
            s.manual_first_yes = True
            return {"requires_second_confirmation":True,"message":"Confirm again to place this order above ₹2,000."}
        invalidate_browse(s)
        order = await browse_tool(s,"place_order",{"confirmation_id":p["confirmation_id"],
                                                   "confirmed":True,"extra_confirmed":bool(high)})
        s.genie.last_order_id = order["order_id"]
        s.order_customer = dict(s.customer)
        s.order_customer_id = order["order_id"]
        s.manual_mode = False
        return {"order_id":order["order_id"],"state":await snapshot(s),"browse_trace":s.browse_trace}

@app.post("/api/browse/reject")
async def browse_reject(request: Request):
    s = current(request)
    async with browse_lock(s):
        s.manual_preview = None
        s.manual_first_yes = False
        return {"message":"Preview cancelled. No order placed."}

# Group invitations are separate random, short-lived capabilities. They never
# grant the host's cookie, bearer token, checkout or private order details.
class GroupAdd(BaseModel):
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")

@app.get("/api/bonus/suggestions")
async def suggestions(request: Request):
    return await context_suggestions(current(request).profile["city"])

@app.post("/api/group/create")
async def create_group(request: Request):
    s=current(request)
    async with browse_lock(s):
        if group_active(s): return group_info(s)
        if s.manual_preview or s.genie.guard.is_active():
            raise HTTPException(409,"Reject or finish your pending preview before sharing.")
        cart=await browse_tool(s,"view_cart")
        if cart["items"] and not s.manual_mode:
            raise HTTPException(409,"Clear or finish your Genie cart before sharing.")
        revoke_group(s)
        invalidate_browse(s)
        s.group_code=secrets.token_urlsafe(32)
        s.group_expires=time.monotonic()+GROUP_TTL
        groups[s.group_code]=request.cookies[COOKIE]
        return group_info(s)

@app.post("/api/group/close")
async def close_group(request: Request):
    s=current(request)
    async with browse_lock(s):
        revoke_group(s)
        return {"closed":True}

def public_group_cart(cart):
    return {"items":[{k:i[k] for k in ("dish_id","name","price","quantity","subtotal") if k in i}
                     for i in cart["items"]], "total":cart["total"]}

def group_result(s,cart):
    return {"profile":{k:s.profile[k] for k in ("city","diet","allergens")},
            "budget":s.profile["budget"] if s.profile.get("budget_enabled",True) else None,
            "cart":public_group_cart(cart)}

@app.get("/api/group/state")
async def guest_group_state(request: Request):
    s,code=group_session(request)
    return group_result(s,await browse_tool(s,"view_cart"))

@app.get("/api/group/restaurants")
async def guest_group_restaurants(request: Request):
    s,code=group_session(request)
    return await restaurants_for(s)

@app.get("/api/group/restaurants/{restaurant_id}")
async def guest_group_menu(restaurant_id: str,request: Request):
    s,code=group_session(request)
    return await menu_for(s,restaurant_id)

@app.post("/api/group/add")
async def guest_group_add(body: GroupAdd, request: Request):
    s,code=group_session(request)
    state=await change_session_cart(s,BrowseQuantity(dish_id=body.dish_id,quantity=1),group_code=code)
    return group_result(s,state["cart"])
