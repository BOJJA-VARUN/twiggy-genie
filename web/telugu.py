"""Bounded Telugu / Telugu-English food request normalization.

Unknown words or restrictions are not dropped. Only exact confirmation
phrases become yes/no. The existing agent still enforces all guardrails.
"""
import re
import unicodedata

CLARIFY = "మీ అభ్యర్థన పూర్తిగా అర్థం కాలేదు. వంటకం, బడ్జెట్ లేదా అలర్జీ వివరాలను స్పష్టంగా తెలుగులో లేదా ఇంగ్లీషులో చెప్పండి. ఆర్డర్ చేయలేదు."
MARKERS = re.compile(r"[\u0c00-\u0c7f]|\b(?:naaku|naku|kaavali|kavali|ivvandi|ivvu|cheyandi|cheyyandi|cheyyi|cheyi|lopu|lone|lo|vaddu|vaddhu|lekunda|lenidi|unna|undi|unnayi|nimishallo|nimishalu|rupayala|rupayalu|roopayalu|karam|kaaram|aakali|akali|avunu|kaadu|ledhu|ledu|chupinchu|chupinchandi|choopinchandi|ekkada|rendu|okati|modatidi|rendavadi|pappu|verusenaga|palukulu)\b",re.I)
YES = {"avunu","avunu confirm cheyandi","avunu confirm cheyyandi","అవును","అవును కన్ఫర్మ్ చేయండి","అవును కన్ఫర్మ్ చెయ్యండి"}
NO = {"vaddu","vaddhu","kaadu","ledu","ledhu","వద్దు","కాదు","లేదు"}
EXACT = {
    "na cart chupinchu":"show my cart","na cart chupinchandi":"show my cart","naa cart chupinchandi":"show my cart",
    "నా కార్ట్ చూపించండి":"show my cart","నా కార్ట్ చూపించు":"show my cart",
    "na order ekkada":"where is my order","naa order ekkada":"where is my order","నా ఆర్డర్ ఎక్కడ":"where is my order",
    "cart clear cheyandi":"clear my cart","cart clear cheyyandi":"clear my cart","కార్ట్ క్లియర్ చేయండి":"clear my cart",
    "order cancel cheyandi":"cancel my order","order cancel cheyyandi":"cancel my order","ఆర్డర్ క్యాన్సిల్ చేయండి":"cancel my order",
    "rendu cheyandi":"make it two","rendu cheyyandi":"make it two","రెండు చేయండి":"make it two",
    "modatidi":"1","మొదటిది":"1","rendavadi":"2","రెండవది":"2","మూడవది":"3",
}
# Insert longer aliases first. All recognized restrictions become English,
# which is processed by the same intent engine as ordinary English requests.
ALIASES = {
 "వేరుశెనగలు":"peanut","వేరుశెనగ":"peanut","పల్లీలు":"peanut","పల్లీ":"peanut",
 "pallilu":"peanut","palli":"peanut","verusenaga":"peanut","verusenagalu":"peanut","verusenaga pappu":"peanut",
 "పాలు":"dairy","పాల పదార్థాలు":"dairy","paalu":"dairy","palu":"dairy","పాల ఉత్పత్తులు":"dairy",
 "గుడ్లు":"egg","గుడ్డు":"egg","guddu":"egg","gudlu":"egg",
 "గ్లూటెన్":"gluten","గోధుమ":"gluten","godhuma":"gluten","సోయా":"soy","soya":"soy",
 "షెల్ఫిష్":"shellfish","ట్రీ నట్స్":"tree nut","బాదం":"tree nut","జీడిపప్పు":"tree nut",
 "బిర్యానీ":"biryani","బిర్యాని":"biryani","చికెన్":"chicken","పనీర్":"paneer","పన్నీర్":"paneer",
 "మటన్":"mutton","దోసె":"dosa","దోస":"dosa","ఇడ్లీ":"idli","ఇడ్లి":"idli","సాంబార్":"sambar",
 "గులాబ్ జామున్":"gulab jamun","గులాబ్ జాము":"gulab jamun","పులిహోర":"lemon rice",
 "రొయ్యల కర్రీ":"prawn curry","రొయ్యలు":"prawn curry","royyala curry":"prawn curry",
 "మసాలా":"masala","ఫ్రైడ్ రైస్":"fried rice","మంచూరియన్":"manchurian","నూడుల్స్":"noodles",
 "వెజ్":"veg","వెజిటేరియన్":"vegetarian","శాకాహారం":"vegetarian","shakaharam":"vegetarian",
 "నాన్ వెజ్":"nonveg","నాన్ వెజిటేరియన్":"nonveg","మాంసాహారం":"nonveg","జైన్":"jain",
 "స్పైసీ":"spicy","స్పైసి":"spicy","కారం":"spicy","కారంగా":"spicy","కారమైన":"spicy","karam":"spicy","kaaram":"spicy","karamga":"spicy",
 "తీపి":"dessert","teepi":"dessert","డెజర్ట్":"dessert","చైనీస్":"chinese",
 "టిఫిన్":"breakfast","అల్పాహారం":"breakfast","లంచ్":"lunch","డిన్నర్":"dinner",
 "భోజనం":"food","ఆహారం":"food","తిండి":"food","ఫుడ్":"food","food":"food",
 "తేలికైన":"light","ఆరోగ్యకరమైన":"healthy","ఆర్డర్":"order","బడ్జెట్":"budget",
 "రూపాయల":"rupees","రూపాయలు":"rupees","రూపాయల్లో":"rupees under-marker",
 "rupayala":"rupees","rupayalu":"rupees","roopayalu":"rupees","రూపాయలలో":"rupees under-marker",
 "లోపు":"under-marker","లో":"under-marker","లోనే":"under-marker","lopu":"under-marker","lone":"under-marker","lo":"under-marker",
 "నిమిషాల్లో":"minutes within-marker","నిమిషాలలో":"minutes within-marker","నిమిషాల":"minutes","నిమిషాలు":"minutes",
 "nimishallo":"minutes within-marker","nimishalu":"minutes","minute lo":"minutes within-marker",
 "minutes lo":"minutes within-marker","minute lopu":"minutes within-marker","నిమిషాల లోపు":"minutes within-marker",
 "లోపల":"under-marker","lopala":"under-marker",
 "లేకుండా":"without-marker","lekunda":"without-marker","లేని":"without-marker","leni":"without-marker","lenidi":"without-marker",
 "వద్దు":"without-marker","vaddhu":"without-marker","vaddu":"without-marker",
 "అలర్జీ":"allergy-marker","ఎలర్జీ":"allergy-marker","allergy":"allergy-marker",
 "మరియు":"and","మరియు కూడా":"and","mariyu":"and","inka":"and",
 "రెండు":"2","rendu":"2","ఒకటి":"1","okati":"1",
 "నాకు":"","naaku":"","naku":"","కావాలి":"","kaavali":"","kavali":"","కావలెను":"",
 "ఇవ్వండి":"","ivvandi":"","ivvu":"","చేయండి":"","cheyandi":"","cheyyandi":"","cheyyi":"","cheyi":"",
 "తెప్పించండి":"","తెప్పించు":"","నాకు ఆకలిగా ఉంది":"food","aakali":"food","akali":"food",
 "వస్తుంది":"","వచ్చే":"","వచ్చేలా":"","raavali":"","ravali":"","వచ్చాలి":"","రావాలి":"",
 "ఉంది":"","undi":"","ఉన్న":"","unna":"","ఏదైనా":"","edaina":"","ఏదైన":"","ఏదైనా ఒక":"",
 "దయచేసి":"","please":"","పైన కాదు":"unsupported-marker",
}
ALLERGEN = r"(?:tree nut|peanuts?|dairy|egg|gluten|soy|shellfish)"
# Allow only catalog/messaging vocabulary used by the existing parser.
WORDS = set("""order food veg vegetarian nonveg non vegetarian jain spicy light healthy
dessert chinese breakfast lunch dinner street south north indian biryani paneer chicken
mutton dosa idli sambar masala gulab jamun lemon rice prawn curry crab fish fry fried
noodles manchurian chilli kadai butter dal thali quinoa salad khichdi millet sprouts
chaat rava upma medu vada pav bhaji bhel puri dabeli aloo paratha chole bhature
chocolate brownie fruit custard rasmalai peanut peanuts tree nut dairy egg gluten soy
shellfish under in minutes without allergic to no for two one something budget
rs rupees from regular special large combo hyderabadi dum mysore with get want
i am a an the please""".split())

def normalize_telugu(message):
    """Return (normalized, detected, clarification_or_none)."""
    text = unicodedata.normalize("NFC", message.strip()).lower()
    text = re.sub(r"\s+", " ", text).strip(" .!?।")
    if not MARKERS.search(text) and text not in YES | NO | EXACT.keys():
        return message, False, None
    if text in YES: return "yes", True, None
    if text in NO: return "no", True, None
    if text in EXACT: return EXACT[text], True, None
    # Convert Indian numerals, allow ordinary phrase punctuation only.
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    text = text.replace("₹"," rupees ").replace(","," ").replace("!"," ").replace("?"," ").replace("।"," ")
    text = re.sub(r"\s+", " ", text).strip()
    # Token boundaries use whitespace, not Unicode word boundaries (Telugu
    # combining characters are not reliably matched by Python's \\b).
    for a,b in sorted(ALIASES.items(),key=lambda pair:-len(pair[0])):
        text = re.sub(r"(?<!\S)"+re.escape(a)+r"(?!\S)",b,text)
    text = " ".join(text.split())
    text = re.sub(r"\bnonveg without-marker\b","veg",text)
    # Explicit post-nominal Telugu exclusions. Lists require a separate
    # recognized exclusion for every allergen; ambiguous lists fail closed.
    text = re.sub(r"("+ALLERGEN+r")\s+without-marker",r"without \1",text)
    text = re.sub(r"without-marker\s+("+ALLERGEN+r")",r"without \1",text)
    text = re.sub(r"("+ALLERGEN+r")\s+(?:కి |ki |ku |కు )?allergy-marker",r"allergic to \1",text)
    for _ in range(6):
        text = re.sub(r"(without|allergic to) ("+ALLERGEN+r") and ("+ALLERGEN+r")",r"\1 \2 without \3",text)
    text = re.sub(r"(\d+)\s+minutes\s+(?:within-marker|under-marker)",r"in \1 minutes",text)
    text = re.sub(r"(\d+)(?:\s+rupees)?\s+under-marker",r"under \1",text)
    text = " ".join(text.split())
    # No unrecognized word, script, negation or numeric structure should
    # accidentally turn into an unconstrained order.
    if any(w not in WORDS and not re.fullmatch(r"[0-9]+",w) for w in text.split()):
        return message, True, CLARIFY
    if not text or text in {"order","no"}:
        return message, True, CLARIFY
    # A bare allergen with an exclusion elsewhere is ambiguous.
    if re.search(r"\b(?:without|allergic to|no)\b",text):
        remainder=re.sub(r"\b(?:without|allergic to|no)\s+"+ALLERGEN+r"\b","",text)
        if re.search(r"\b"+ALLERGEN+r"\b",remainder) or re.search(r"\b(?:without|allergic|no)\b",remainder):
            return message, True, CLARIFY
    # Budget/ETA numerals are kept exactly; remaining numeric values must
    # be explicit leading quantities (recognized by the existing parser).
    remainder=re.sub(r"\b(?:under [0-9]+|in [0-9]+ minutes)\b","",text)
    remainder=remainder.strip()
    if re.search(r"\d",remainder):
        # Move quantity before dish text, after the optional word 'order'.
        if not re.fullmatch(r"(?:order )?[0-9]+ (?:paneer|chicken|mutton|veg dum|egg|dosa|idli|masala dosa|mysore masala dosa|gulab jamun|vada|biryani|prawn|fish|medu vada|chole|dal|aloo|quinoa|rava|lemon rice|veg manchurian|veg hakka|fruit custard|rasmalai|chocolate brownie)(?: [a-z]+)*",remainder) or re.search(r"\b(?:rupees|rs|budget|minutes)\b",remainder):
            return message, True, CLARIFY
    if re.search(r"\b(?:under|in)\b",re.sub(r"\b(?:under [0-9]+|in [0-9]+ minutes)\b","",text)):
        return message, True, CLARIFY
    return text, True, None

def telugu_reply(message):
    """Translate standard reply framing, keep factual menu text verbatim."""
    phrases = {
        "Here are some dishes matching your preferences:":"మీ అభిరుచులకు సరిపోయే వంటకాలు ఇవి:",
        "Which option would you like?":"మీకు ఏ ఎంపిక కావాలి?",
        "Your order preview:":"మీ ఆర్డర్ వివరాలు:",
        "Reply yes to confirm or no to reject. No order has been placed yet.":"ఆర్డర్ నిర్ధారించడానికి అవును (yes), వద్దంటే కాదు (no) అని చెప్పండి. ఇంకా ఆర్డర్ చేయలేదు.",
        "This order requires two separate confirmations.":"ఈ ఆర్డర్‌కు రెండుసార్లు నిర్ధారణ అవసరం.",
        "Your order exceeds Rs. 2000. Please confirm again to proceed.":"మీ ఆర్డర్ ₹2000 కంటే ఎక్కువ. కొనసాగడానికి మరోసారి నిర్ధారించండి.",
        "Order placed successfully!":"ఆర్డర్ విజయవంతంగా నమోదైంది!",
        "Your cart is empty.":"మీ కార్ట్ ఖాళీగా ఉంది.",
        "Your current cart:":"మీ కార్ట్ వివరాలు:",
        "What kind of food would you like?":"మీకు ఎలాంటి ఆహారం కావాలి?",
        "There is no active order awaiting confirmation.":"నిర్ధారించాల్సిన ఆర్డర్ ఏదీ లేదు.",
        "Order confirmation cancelled. No order was placed.":"ఆర్డర్ నిర్ధారణ రద్దయింది. ఆర్డర్ చేయలేదు.",
        "Estimated delivery:":"అంచనా డెలివరీ సమయం:",
        "Total:":"మొత్తం:",
        "approximately":"సుమారు",
        " minutes.":" నిమిషాలు.",
        " minutes":" నిమిషాలు",
    }
    for english,telugu in phrases.items(): message=message.replace(english,telugu)
    return message
