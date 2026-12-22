"""Deterministic Hinglish support and optional city-level weather suggestions."""
import re
import time
from datetime import datetime, timezone, timedelta

import httpx

IST = timezone(timedelta(hours=5, minutes=30))
CITIES = {"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),
          "Delhi":(28.6139,77.2090),"Hyderabad":(17.385,78.4867),
          "Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}
weather_cache = {}
# This is a bounded phrase dictionary rather than general translation.
ALIASES = {
    "moongfali":"peanut","mungfali":"peanut","mufali":"peanut","मूंगफली":"peanut",
    "doodh":"dairy","दूध":"dairy","anda":"egg","अंडा":"egg",
    "maida":"gluten","मैदा":"gluten","soya":"soy","सोया":"soy",
    "badam":"tree nut","बादाम":"tree nut","jhinga":"prawn","झींगा":"prawn",
    "teekha":"spicy","tikha":"spicy","तीखा":"spicy","मसालेदार":"spicy",
    "shakahari":"vegetarian","शाकाहारी":"vegetarian",
    "maansahari":"non vegetarian","मांसाहारी":"non vegetarian",
    "biryani":"biryani","बिरयानी":"biryani","पनीर":"paneer","चिकन":"chicken",
    "डोसा":"dosa","इडली":"idli","जैन":"jain","वेज":"veg","नॉन वेज":"nonveg",
    "हल्का":"light","halka":"light","meetha":"dessert","मीठा":"dessert",
    "नाश्ता":"breakfast","nashta":"breakfast","खाना":"food","khana":"food",
    "रात का खाना":"dinner","subah":"morning","दोपहर":"lunch",
}
HINDI_MARKERS = re.compile(r"[\u0900-\u097f]|\b(?:mujhe|mere|mera|chahiye|chiye|karo|kar do|kuch|teekha|tikha|khana|mangao|mangwao|bina|nahi|nahin|mat|haan|han|rupaye|rupay|se kam|ke andar|andar|mein|dilao|dikhao|kitna|kahan|kahaan|doosra|pehla|dusra|wala|wali|badhao|hatao|sasta|jaldi|lagta|hai|halka|nashta|shakahari|maansahari|moongfali|anda|doodh|meetha)\b",re.I)
ALLERGEN_TERMS = r"(?:peanuts?|tree nuts?|dairy|egg|gluten|soy|shellfish)"
CONFIRM = {"haan","han","ha","हाँ","हां","जी हाँ","confirm karo","haan confirm karo","haan order karo","haan kar do","हाँ ऑर्डर करो"}
REJECT = {"nahi","nahin","na","नहीं","मत करो","cancel confirmation","nahi confirm mat karo"}
def normalize_hinglish(message):
    """Return (translated, was_hinglish, clarification_or_none).

    English and unsupported ambiguous exclusion requests must not be
    silently weakened. Confirmation translations are exact phrases only.
    """
    text = message.strip()
    if text.lower().strip(" .!?") not in CONFIRM | REJECT and not HINDI_MARKERS.search(text):
        return text, False, None
    t = text.lower().strip(" .!?")
    if t in CONFIRM:return "yes",True,None
    if t in REJECT:return "no",True,None
    for a,b in sorted(ALIASES.items(),key=lambda p:-len(p[0])):
        t=re.sub(r"(?<!\w)"+re.escape(a)+r"(?!\w)", b,t)
    # Preserve explicit numeric constraints and avoid turning unclear numeric
    # commands into an unconstrained search.
    t=re.sub(r"(\d+)\s*(?:min(?:ute)?s?|मिनट)\s*(?:mein|me|ke andar|में|के अंदर)",r"in \1 minutes",t)
    t=re.sub(r"(\d+)\s*(?:rupaye|rupay|rupees?|रुपये|रुपए|rs\.?|₹)?\s*(?:ke andar|se kam|tak|के अंदर|से कम|तक|mein|me|में)",r"under \1",t)
    t=re.sub(r"(\d+)\s*(?:min(?:ute)?s?|मिनट)\s*(?:mein|me|ke andar|में|के अंदर)",r"in \1 minutes",t)
    t=re.sub(r"(?:bina|without|बिना)\s+("+ALLERGEN_TERMS+r")",r"without \1",t)
    t=re.sub(r"("+ALLERGEN_TERMS+r")\s*(?:nahi|nahin|mat|नहीं|मत)(?:\s*(?:chahiye|dalna|चाहिए|डालना))?",r"without \1",t)
    t=re.sub(r"("+ALLERGEN_TERMS+r")\s*(?:se|ki|से|की)?\s*(?:allergy|एलर्जी)(?:\s*(?:hai|है))?",r"allergic to \1",t)
    t=re.sub(r"(?:mujhe|मुझे)\s+allergy\s+(?:hai|है)\s+("+ALLERGEN_TERMS+r")",r"allergic to \1",t)
    t=re.sub(r"(?:pehla|पहला)\s*(?:option|wala|वाला)?$", "1", t)
    t=re.sub(r"(?:dusra|doosra|दूसरा)\s*(?:option|wala|वाला)?$", "2", t)
    t=re.sub(r"^(?:ise|isko|इसे|इसको)?\s*(?:do|दो|2)\s*(?:kar do|karo|कर दो|करो)$","make it two",t)
    t=re.sub(r"^(?:mera|मेरा)?\s*cart\s*(?:dikhao|दिखाओ)$","show my cart",t)
    t=re.sub(r"^(?:mera|मेरा)?\s*order\s*(?:kahan|kahaan|कहाँ|कहां)\s*(?:hai|है)?$","where is my order",t)
    t=re.sub(r"^(?:mera|मेरा)?\s*order\s*cancel\s*(?:karo|करो)$","cancel my order",t)
    t=re.sub(r"^(?:cart\s*clear|clear\s*cart)\s*(?:karo|करो)$","clear my cart",t)
    for _ in range(6):
        t=re.sub(r"(without|allergic to) ("+ALLERGEN_TERMS+r")\s*(?:aur|and|और)\s*("+ALLERGEN_TERMS+r")",r"\1 \2, without \3",t)
    # A negation, limit or allergy we did not recognize must ask, not order.
    if re.search(r"\b(?:nahi|nahin|mat|bina|se kam|ke andar|allergy|tak|rupaye|rupay|andar|aur|mein)\b|नहीं|मत|बिना|एलर्जी|से कम|के अंदर|रुपये|तक",t):
        return text,True,"Please clarify your exact budget, allergy or restriction in English. No order was placed."
    if re.search(r"\b(?:haan|han|ha|confirm)\b|हाँ|हां",t):
        return text,True,"Please reply yes or no separately after reviewing the current order preview."
    # Common order words, remove particles only after processing restrictions.
    t=re.sub(r"\b(?:do)\s+(?=paneer|chicken|veg|biryani|dosa|idli)","2 ",t)
    t=re.sub(r"\b(?:mujhe|mere liye|mera|kuch|chahiye|chiye|karo|kar do|mangao|mangwao|dilao|dikhao|hai|jaldi)\b|मुझे|मेरे लिए|कुछ|चाहिए|करो|मंगाओ|दिलाओ|दिखाओ|है|जल्दी"," ",t)
    # Devanagari not in the phrase dictionary is not silently ignored.
    if re.search(r"[\u0900-\u097f]",t):
        return text,True,"I support common Hinglish food phrases. Please restate any unknown words in English."
    if re.search(r"\b(?:without|allergic to)\b",t):
        remainder=re.sub(r"(?:without|allergic to|no)\s+"+ALLERGEN_TERMS,"",t)
        if re.search(r"\b"+ALLERGEN_TERMS+r"\b",remainder):
            return text,True,"Please state every excluded allergen separately in English."
    if re.search(r"\b(?:and|or)\b",t) and re.search(r"\b(?:without|allergic to)\b",t):
        return text,True,"Please list each excluded allergen separately in English."
    if re.search(r"\b(?:sasta|tak|se zyada|ke upar|kam|zyada|lagbhag)\b",t):
        return text,True,"Please specify your exact budget or quantity in English."
    t=" ".join(t.split())
    if not t:return text,True,"What would you like to eat? Please name a dish or food preference."
    return t,True,None

async def city_weather(city):
    now=time.monotonic()
    if city in weather_cache and weather_cache[city][0]>now:
        return weather_cache[city][1]
    if city not in CITIES:return None
    lat,lon=CITIES[city]
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response=await client.get("https://api.open-meteo.com/v1/forecast",
                params={"latitude":lat,"longitude":lon,"current":"temperature_2m,precipitation,weather_code","timezone":"Asia/Kolkata"})
            response.raise_for_status()
            current=response.json()["current"]
            result={"temperature_c":float(current["temperature_2m"]),"precipitation_mm":float(current["precipitation"]),
                    "weather_code":int(current["weather_code"]),"time":str(current["time"]),"source":"Open-Meteo (city-centre model estimate)"}
    except (httpx.HTTPError,ValueError,TypeError,KeyError):
        result=None
    weather_cache[city]=(now+(900 if result else 90),result)
    return result

def recommend_by_context(hour, weather):
    if 5<=hour<11: meal,prompt="Breakfast","Idli Sambar"
    elif 11<=hour<16: meal,prompt="Lunch","Healthy food"
    elif 16<=hour<19: meal,prompt="Evening snack","Street food"
    else: meal,prompt="Dinner","Biryani"
    hints=[{"title":meal+" inspiration","prompt":prompt}]
    if weather:
        if weather["precipitation_mm"]>0 or 51<=weather["weather_code"]<=99:
            hints.append({"title":"Rainy-weather comfort food","prompt":"Something spicy"})
        elif weather["temperature_c"]>=33:
            hints.append({"title":"Hot-weather light meal","prompt":"Quinoa Salad"})
        elif weather["temperature_c"]<=20:
            hints.append({"title":"Cool-weather warm meal","prompt":"South Indian food"})
        else:hints.append({"title":"Mild-weather treat","prompt":"Street food"})
    return hints

async def context_suggestions(city):
    dt=datetime.now(IST)
    weather=await city_weather(city)
    return {"city":city,"hour":dt.hour,"local_time":dt.strftime("%H:%M"),"weather":weather,
            "suggestions":recommend_by_context(dt.hour,weather)}

def hinglish_reply(message):
    """Localize common framing, preserving dish names, amounts, and IDs."""
    phrases={
        "Here are some dishes matching your preferences:":"Aapki preferences ke hisaab se ye dishes mil rahi hain:",
        "Which option would you like?":"Aap kaunsa option lena chahenge?",
        "Your order preview:":"Aapka order preview:",
        "Reply yes to confirm or no to reject. No order has been placed yet.":"Confirm karne ke liye yes, reject karne ke liye no likhiye. Abhi order place nahi hua hai.",
        "This order requires two separate confirmations.":"Is order ke liye do alag confirmations chahiye.",
        "Order placed successfully!":"Order successfully place ho gaya!",
        "Your cart is empty.":"Aapka cart khaali hai.",
        "What kind of food would you like?":"Aapko kis tarah ka khana chahiye?",
        "There is no active order awaiting confirmation.":"Abhi koi order confirmation ke liye pending nahi hai.",
    }
    for english,hindi in phrases.items():
        message=message.replace(english,hindi)
    return message
