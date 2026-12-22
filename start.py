"""One container, three managed processes. Expose only the web port."""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
env = os.environ.copy()
env.update({
    "AGENT_MODE":"mock",
    "COMMERCE_API_URL":"http://127.0.0.1:8000",
    "TWIGGY_COMMERCE_URL":"http://127.0.0.1:8000",
    "MCP_SERVER_URL":"http://127.0.0.1:8001/mcp",
    "MCP_URL":"http://127.0.0.1:8001/mcp",
    "TWIGGY_MCP_URL":"http://127.0.0.1:8001/mcp",
    "PYTHONUNBUFFERED":"1"
})
db = Path(env.get("TWIGGY_DB_PATH", str(ROOT / "twiggy.db"))).resolve()
env["TWIGGY_DB_PATH"] = str(db)
db.parent.mkdir(parents=True, exist_ok=True)
legacy = ROOT / "twiggy.db"
if legacy.resolve() != db:
    if legacy.exists() or legacy.is_symlink():
        raise RuntimeError("twiggy.db points to a different database. Refusing to start.")
    # Linux deployment: compatibility for any legacy module with literal twiggy.db.
    legacy.symlink_to(db)
port = int(env.get("PORT", "8002"))
if port in (8000,8001):
    raise RuntimeError("Public port must differ from internal service ports.")
children = []

def spawn(name, args):
    p = subprocess.Popen([sys.executable, "-m", *args], env=env, cwd=ROOT)
    children.append((name,p))
    return p

def check_children():
    for name,p in children:
        status = p.poll()
        if status is not None:
            raise RuntimeError(f"{name} exited ({status})")

def wait_health(port, deadline=60):
    start=time.monotonic()
    while time.monotonic()-start < deadline:
        check_children()
        try:
            with urlopen(f"http://127.0.0.1:{port}/health",timeout=2) as r:
                if r.status==200:
                    return
        except OSError:
            pass
        time.sleep(.5)
    raise RuntimeError(f"Service on {port} did not become healthy")

def wait_mcp(deadline=60):
    start=time.monotonic()
    while time.monotonic()-start < deadline:
        check_children()
        try:
            with socket.create_connection(("127.0.0.1",8001), timeout=2):
                return
        except OSError:
            time.sleep(.5)
    raise RuntimeError("MCP server did not start")

def shutdown(*_):
    raise KeyboardInterrupt()

def main():
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    try:
        subprocess.run([sys.executable,"import_dataset.py"],cwd=ROOT,env=env,check=True)
        spawn("Commerce API",["uvicorn","backend.app.main:app","--host","127.0.0.1","--port","8000"])
        wait_health(8000)
        spawn("MCP",["mcp_server.server"])
        wait_mcp()
        spawn("Web",["uvicorn","web.app:app","--host","0.0.0.0","--port",str(port)])
        wait_health(port)
        print(f"All services running. Web port {port}.",flush=True)
        while True:
            check_children()
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping services.",flush=True)
    finally:
        for _,p in reversed(children):
            if p.poll() is None:p.terminate()
        for _,p in reversed(children):
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    main()
