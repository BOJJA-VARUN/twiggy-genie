# Twiggy Genie Web demo

Copy the web/ directory into the existing project root. No existing agent,
MCP or Commerce files are replaced. Use the existing virtual environment.

Start these services in separate PowerShell terminals:
- python -m uvicorn backend.app.main:app --port 8000
- python -m mcp_server.server
- python -m uvicorn web.app:app --host 127.0.0.1 --port 8002

Open http://127.0.0.1:8002/ and create a demo profile.

Use one web worker: sessions are in memory and expire after 8 hours, with a
500-session capacity. Changing profiles creates a new demo identity. The
Commerce API remains the authority for cart/order validation.

This is a mock-mode demo, not a real restaurant purchase or GPS service.
Chat progress and agent-recorded commerce calls are streamed as newline-delimited
JSON. The food discovery stage has a progress message because the existing
discovery code uses its own MCP client. The mock agent returns a completed
response (not model token-by-token output). The cart and simulated order status
refresh every five seconds. The existing agent controls confirmation and all
quantity edits.

The local URL is not accessible to evaluators on other machines. Hosting,
HTTPS, persistent sessions/database and deployment safeguards are a separate
step. TWIGGY_SECURE_COOKIE=1 enables Secure cookies when hosted over HTTPS.

## Voice and contact update

After replacing the web/ files, restart the web server and refresh the page.
Click the microphone and allow permission. Speak in English (Indian English
recognition), check the resulting transcript and press Send. For option numbers,
"option two" is normalized to "2". Voice cannot bypass the confirmation guard.
Select "Read replies aloud" to enable browser text-to-speech. Microphone support
varies by browser and device; an online recognition service may process audio.
Twiggy receives only the reviewed text, not an audio recording. No OpenAI
speech API or paid credits are used.

The latest order displays the catalog restaurant and assigned delivery partner.
The dataset has no real contact phone numbers; .invalid addresses are only demo
references, not deliverable email addresses. The contact dialog simulates a
status response for this authenticated session's own latest order, and never
sends a message to a real person. Partner contact is disabled after completion
or cancellation. The API does not manufacture phone numbers.
