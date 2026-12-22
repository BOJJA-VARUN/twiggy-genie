"""After Render deployment, generate a static Vercel project from current UI."""
import json
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

root = Path(__file__).resolve().parent
if len(sys.argv) != 2:
    sys.exit("Usage: python prepare_vercel.py https://YOUR-ACTUAL-BACKEND.onrender.com")
url = sys.argv[1].rstrip("/")
parsed = urlsplit(url)
if (parsed.scheme != "https" or not parsed.netloc or
    parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
    sys.exit("Provide the deployed HTTPS backend origin only (no path or credentials).")
out = root / "vercel_frontend"
(out/"static").mkdir(parents=True,exist_ok=True)
source = root/"web"/"static"
shutil.copy2(source/"index.html",out/"index.html")
for item in source.iterdir():
    if item.is_file() and item.name != "index.html":
        shutil.copy2(item,out/"static"/item.name)
config = {"rewrites":[
    {"source":"/api/:path*","destination":url+"/api/:path*"},
    {"source":"/health","destination":url+"/health"}
]}
(out/"vercel.json").write_text(json.dumps(config,indent=2)+"\n",encoding="utf-8")
print("Created:",out)
print("Vercel Root Directory: vercel_frontend")
print("Framework preset: Other; leave build command empty; output directory .")
print("After Vercel deploy, set TWIGGY_ALLOWED_ORIGINS to your exact Vercel HTTPS origin in Render.")
