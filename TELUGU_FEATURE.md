# Telugu support (telugu-v1)

This update adds deterministic Telugu and Telugu-English ordering to the web
chat. It does not change any catalog IDs, commerce policy, MCP tools or
existing group order/voice/weather features.

## Demo
Open Ask Genie and try:
- నాకు 300 రూపాయల లోపు కారంగా వెజ్ ఫుడ్ కావాలి
- naaku 300 rupayala lopu spicy veg food kavali
- నాకు 30 నిమిషాల్లో వెజ్ బిర్యానీ కావాలి
- నాకు పల్లీలు లేకుండా వెజ్ ఫుడ్ కావాలి
- నా కార్ట్ చూపించండి
- నా ఆర్డర్ ఎక్కడ
- రెండు చేయండి
- అవును (yes), కాదు or వద్దు (no) after reviewing a preview.

Select Telugu in Voice language and enable Read replies aloud if desired.
Click the microphone and say "హే జీనీ, నాకు కారంగా వెజ్ ఫుడ్ కావాలి".
Review the draft before clicking Send; speech does not automatically order.
Recognition and Telugu text-to-speech availability depend on browser and OS.

## Safety and limitations
A bounded phrase dictionary supports common requests in Telugu script and
Roman Telugu, explicit budget/ETA/quantity terms and known catalog allergens.
Unrecognized or ambiguous phrases ask for clarification; only exact supported
confirmation phrases map to yes/no. The English agent/commerce guardrails
remain authoritative. Replies translate common framing but preserve the actual
catalog dish names, restaurant names, prices and IDs. This is not general
Telugu translation or a fully localized website. Telugu speech synthesis
requires an installed/available Telugu voice. No paid API is used.

## Local tests
From the project root, with the existing venv active:
```powershell
python test_telugu_stub.py
python test_bonus_stub.py
```
These use fake MCP and fake agent responses. They are not full live speech or
real agent tests. Stop the old start.py process with Ctrl+C, then restart:
```powershell
python start.py
```
In another terminal:
```powershell
Invoke-RestMethod http://127.0.0.1:8002/health
python verify_public_mcp.py http://127.0.0.1:8002
```
Expect revision telugu-v1. Run the demo examples in the actual UI.

## Deploy
```powershell
python prepare_vercel.py https://twiggy-genie-b40c.onrender.com
git add web/app.py web/telugu.py web/static/app.js web/static/index.html test_telugu_stub.py TELUGU_FEATURE.md vercel_frontend
git diff --cached --name-only
git commit -m "Add Telugu and Roman Telugu voice and ordering support"
git push origin main
```
Wait for Render and Vercel, then re-test:
```powershell
Invoke-RestMethod https://twiggy-genie-b40c.onrender.com/health
python verify_public_mcp.py https://twiggy-genie-b40c.onrender.com
```
Confirm telugu-v1, hard refresh the live Vercel UI, and test the Telugu
commands and voice in a supported browser before submission.
