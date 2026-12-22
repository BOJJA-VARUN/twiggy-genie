# Twiggy Genie deployment (Docker + Render + Vercel)

1. Back up the existing project. Extract this update at the project root,
   keeping the current dataset and web/static assets. This replaces only
   database.py, import_dataset.py, web/app.py and compatible deployment files;
   the other agent, Commerce and MCP code remains intact.
2. Stop all three local services. From the activated venv run:
   `python -m py_compile start.py import_dataset.py backend/app/database.py web/app.py prepare_vercel.py`
   then `python start.py`. Open http://127.0.0.1:8002 and test a complete order.
   The seed script is idempotent; it refuses to overwrite partially populated catalogs.
3. Initialize a private GitHub repository. Inspect the staged files for secrets.
   Do not commit .env, local SQLite databases, personal addresses or access tokens.
   Commit the source, synthetic dataset, Dockerfile, requirements and scripts.
4. Deploy Render via the included render.yaml Blueprint or a Docker web service.
   The default is Free; no paid service is selected. It can sleep and lose its
   SQLite state on restart. For unattended persistent hosting, select a paid
   instance explicitly, attach a 1 GB persistent disk at /var/data, and set
   TWIGGY_DB_PATH=/var/data/twiggy.db. Never use free hosting as an uptime guarantee.
   The single container binds Commerce and MCP internally and publishes only the web service.
   Keep AGENT_MODE=mock, TWIGGY_SECURE_COOKIE=1; no OpenAI key needed.
5. After Render is live, run `python prepare_vercel.py https://ACTUAL-RENDER-URL`.
   Commit vercel_frontend/ and push. Import the repo in Vercel, choose Root
   Directory vercel_frontend, preset Other, no build command, output directory . .
6. Set TWIGGY_ALLOWED_ORIGINS on Render to the exact deployed Vercel HTTPS
   origin. Redeploy if required. Confirm cookies, NDJSON chat, voice,
   contact and order status work via the Vercel production URL.
7. Test the URL from another browser/device. Keep the hosting account active
   until the evaluation deadline. Web sessions are in-memory and expire; the
   paid disk retains database orders but does not preserve live conversations
   across restarts. The existing MVP's internal MCP and Commerce ports are
   intentionally private; additional public evaluation endpoints require
   separate review of authentication and resource URLs.
