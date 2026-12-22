# Twiggy Genie bonus features (bonus-v1)

The update extends the web interface without changing the dataset, public MCP
gateway, core confirmation code, or deterministic mock agent. No paid LLM or
speech API key is required.

## Voice and Hinglish
- Open Ask Genie. Enable Read replies aloud and choose English (India) or
  Hindi / Hinglish microphone recognition. Enable Listen for "Hey Genie"
  if desired, then click the microphone.
- Speak a request; review its text and click Send. Speech never automatically
  confirms or orders. Speech recognition/synthesis depend on browser support,
  microphone permission, HTTPS and possibly the browser vendor's online service.
- Try typing: `mujhe 300 ke andar teekha veg khana chahiye, peanut nahi`,
  then select an option. Try `haan` or `nahi` only when a preview exists.
  Other examples: `mujhe chicken biryani chahiye`, `mera cart dikhao`,
  `मुझे 300 रुपये के अंदर तीखा वेज खाना चाहिए`.
- A bounded phrase dictionary normalizes supported requests; common reply
  framing is localized. It is not a general Hindi translator. Unknown
  restrictions ask for clarification. Profile restrictions remain authoritative.

## Shared group ordering
1. Start a profile (e.g., Bengaluru, vegetarian, peanut excluded, ₹1000).
2. In the cart panel click Create invite, then Copy link.
3. Open the copied link in an incognito window or another browser/device.
4. Choose a restaurant and add a compatible item. The host sees the shared
   cart on refresh (automatic every five seconds while visible).
5. Host clicks Close sharing. The guest link stops working. The host can
   then preview, review customer details and explicitly confirm or reject.
   A second confirmation remains mandatory over ₹2000.
6. Try adding over budget or opening an expired/revoked link. The guest
   cannot confirm, remove items, read customer information, orders, or
   the host's bearer token. Only one restaurant per cart.

Invites are random, expire after two hours, and are stored in memory.
The capability is passed via URL fragment then a request header; anyone
with the link can add to the cart while open, so share only with friends.
The group uses the host profile; the host should include all participants'
dietary/allergen restrictions before sharing. This is not a payment-splitting
or individual guest identity feature. Free Render restarts erase web sessions
and group links. Do not rely on this demo for real allergy safety or delivery.

## Time and weather
On Discover, Meal ideas for you shows time-of-day suggestions (IST).
Weather uses an optional Open-Meteo city-centre current weather model
estimate, cached for 15 minutes. If unavailable, the app still provides
time-based suggestions. No exact user location is requested. Suggestions
are search prompts; real catalog filtering and confirmation still apply.
Weather service use is intended for this noncommercial competition demo.

## Run and verify, locally
From project root, with the existing .venv activated:
```powershell
python test_bonus_stub.py
python start.py
```
Open http://127.0.0.1:8002. Stop older local services before starting.
The test uses fake MCP responses (not full end-to-end evidence).
In another terminal, run:
```powershell
python verify_public_mcp.py http://127.0.0.1:8002
```
Repeat the voice/Hinglish/group/weather walkthrough in the real local UI.
No real order or payment is made.

## Deploy
```powershell
python prepare_vercel.py https://twiggy-genie-b40c.onrender.com
git add web/app.py web/bonus.py web/static/app.js web/static/index.html web/static/style.css web/static/group.html web/static/group.js test_bonus_stub.py test_browse_stub.py BONUS_FEATURES.md vercel_frontend
git commit -m "Add Hinglish, shared group cart and contextual meal suggestions"
git push origin main
```
Keep the GitHub repo and Vercel project connected; the Vercel Root Directory
is vercel_frontend. Keep TWIGGY_ALLOWED_ORIGINS set to the exact deployed
frontend origin on Render. Wait for both deploys, check /health for
revision bonus-v1, then test:
```powershell
python verify_public_mcp.py https://twiggy-genie-b40c.onrender.com
```
Run the UI walkthrough from the live Vercel link with a separate browser
before submitting. Browser speech and weather cannot be verified by the
stub tests. The Render free tier may sleep or reset; guaranteed continuous
uptime is not promised. Do not change an already submitted URL.
