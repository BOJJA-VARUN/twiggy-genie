"""Telugu parser tests + actual web endpoint using fake MCP/agent."""
import json
from web.telugu import normalize_telugu, telugu_reply
from test_browse_stub import app, sessions, Session, WebConversation, TestClient
from unittest.mock import AsyncMock

cases={
 "నాకు 300 రూపాయల లోపు కారంగా వెజ్ ఫుడ్ కావాలి":"under 300 spicy veg food",
 "naaku 300 rupayala lopu spicy veg food kavali":"under 300 spicy veg food",
 "నాకు 30 నిమిషాల్లో వెజ్ బిర్యానీ కావాలి":"in 30 minutes veg biryani",
 "నాకు పల్లీలు లేకుండా వెజ్ ఫుడ్ కావాలి":"without peanut veg food",
 "naaku peanut vaddu veg food kavali":"without peanut veg food",
 "నాకు చికెన్ బిర్యానీ కావాలి":"chicken biryani",
 "నాకు ౩౦౦ లోపు కారంగా వెజ్ ఫుడ్ కావాలి":"under 300 spicy veg food",
 "అవును":"yes", "avunu":"yes", "కాదు":"no","వద్దు":"no",
 "నా కార్ట్ చూపించండి":"show my cart",
 "నా ఆర్డర్ ఎక్కడ":"where is my order",
 "రెండు చేయండి":"make it two",
 "naaku 2 paneer biryani kavali":"2 paneer biryani",
 "నాకు నాన్ వెజ్ వద్దు":"veg",
}
for raw,expected in cases.items():
    assert normalize_telugu(raw)==(expected,True,None),(raw,normalize_telugu(raw))
for raw in ["నాకు పల్లీలు పాలు లేకుండా కావాలి","naaku prawn vaddu","avunu but no","అవును కానీ వద్దు","naaku 300 budget kavali","నాకు చికెన్ వద్దు","naaku fish lekunda kavali","naaku 300 leda 400 lopu food kavali"]:
    assert normalize_telugu(raw)[2],raw
for raw in ["get me a light jain lunch","mujhe veg khana chahiye","yes","no","1","I want chicken biryani"]:
    assert normalize_telugu(raw)==(raw,False,None)
assert "₹272" in telugu_reply("Total: ₹272")
assert "నిర్ధార" in telugu_reply("Reply yes to confirm or no to reject. No order has been placed yet.")
s=Session({"city":"Hyderabad","diet":"veg","allergens":["peanut"],"budget":300},WebConversation("telugu-test"))
sessions["telugu-host"]=s
client=TestClient(app);client.cookies.set("twiggy_session","telugu-host")
s.genie.chat=AsyncMock(return_value={"message":"Here are some dishes matching your preferences:\nWhich option would you like?","confirmation_pending":False})
def post(message):
    return client.post("/api/chat",json={"message":message})
def reply(r):
    assert r.status_code==200
    return next(json.loads(line) for line in r.text.splitlines() if json.loads(line)["type"]=="reply")
r=post("నాకు 300 లోపు వెజ్ ఫుడ్ కావాలి")
assert "మీ అభిరుచులకు" in reply(r)["message"]
s.genie.chat.assert_awaited_once_with("under 300 veg food")
reply(post("1"))
assert s.reply_language=="te"
s.genie.chat.reset_mock()
s.genie.guard.is_active=lambda:True
assert post("అవును").status_code==428  # same customer gate as English
s.genie.chat.assert_not_awaited()
assert reply(post("అవును కానీ వద్దు"))["confirmation_pending"] is False
s.genie.chat.assert_not_awaited()
assert s.genie.mcp.placed==0
assert "te-IN" in client.get("/").text
print("PASS: Telugu script and Roman Telugu, budget/ETA/allergy constraints, explicit confirmations, clarification, web routing and customer gate; no orders placed by Telugu tests")
