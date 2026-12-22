"""Local web safety/bonus contracts with stub MCP; no real/remote orders."""
import asyncio
from unittest.mock import patch, AsyncMock
from test_browse_stub import app, sessions, Session, WebConversation, TestClient
from web.bonus import normalize_hinglish, context_suggestions, recommend_by_context

assert normalize_hinglish("get me a light jain lunch")==("get me a light jain lunch",False,None)
assert normalize_hinglish("mujhe 300 ke andar teekha veg khana chahiye, peanut nahi")[0]=="under 300 spicy veg food , without peanut"
assert normalize_hinglish("haan")[0]=="yes"
assert normalize_hinglish("nahi")[0]=="no"
assert normalize_hinglish("haan but no")[2]
assert normalize_hinglish("mujhe prawn nahi chahiye")[2]
assert normalize_hinglish("mujhe bina peanut dairy veg khana chahiye")[2]
assert "without dairy" in normalize_hinglish("mujhe bina peanut aur dairy veg khana chahiye")[0]
assert "in 30 minutes" in normalize_hinglish("mujhe 30 minute mein khana chahiye")[0]
assert "under 300" in normalize_hinglish("mujhe 300 me khana chahiye")[0]
assert recommend_by_context(8,None)[0]["prompt"]=="Idli Sambar"
assert recommend_by_context(13,{"temperature_c":25,"precipitation_mm":2,"weather_code":61})[1]["prompt"]=="Something spicy"
with patch("web.bonus.city_weather",new=AsyncMock(return_value=None)):
    x=asyncio.run(context_suggestions("Bengaluru"));assert x["weather"] is None and len(x["suggestions"])==1

s=Session({"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500},WebConversation("test"))
sessions["group-host"]=s
owner=TestClient(app);owner.cookies.set("twiggy_session","group-host")
guest=TestClient(app)
assert guest.get("/api/group/state").status_code==404
assert guest.post("/api/group/create").status_code==401
assert guest.get("/static/group.html").status_code==200
s.genie.guard.is_active=lambda:True
assert owner.post("/api/group/create").status_code==409
s.genie.guard.is_active=lambda:False
info=owner.post("/api/group/create").json();code=info["code"]
guest.headers["X-Group-Code"]=code
assert owner.get("/api/state").json()["group"]["code"]==code
assert "description" not in guest.get("/api/group/restaurants").json()[0]
assert len(guest.get("/api/group/restaurants/R001").json()["dishes"])==1
assert guest.post("/api/group/add",json={"dish_id":"D0002"}).status_code==400
assert guest.post("/api/group/add",json={"dish_id":"D0001"}).json()["cart"]["total"]==250
x=guest.post("/api/group/add",json={"dish_id":"D0001"}).json()
assert x["cart"]["total"]==500 and x["cart"]["items"][0]["quantity"]==2
assert set(x)=={"profile","budget","cart"}
assert guest.post("/api/group/add",json={"dish_id":"D0001"}).status_code==400
assert owner.get("/api/state").json()["cart"]["total"]==500
assert guest.post("/api/browse/confirm",json={"confirmed":True}).status_code==401
assert owner.post("/api/browse/preview").status_code==409
assert owner.post("/api/chat",json={"message":"yes"}).status_code==409
assert owner.post("/api/group/close").status_code==200
assert guest.get("/api/group/state").status_code==404
assert guest.post("/api/group/add",json={"dish_id":"D0001"}).status_code==404
assert owner.post("/api/browse/preview").json()["total"]==500
assert s.genie.mcp.placed==0
assert owner.post("/api/browse/reject").status_code==200
code=owner.post("/api/group/create").json()["code"]
guest.headers["X-Group-Code"]=code
s.group_expires=0
assert guest.get("/api/group/state").status_code==404
print("PASS: bounded Hinglish, allergy clarification, contextual suggestions, private shared cart, guest isolation, budget/diet, expiry, host-only checkout")
