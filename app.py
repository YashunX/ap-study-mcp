"""Vercel ASGI entry point; the stdio entry point remains available."""
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from fastapi import FastAPI
from mcp.server.transport_security import TransportSecuritySettings
from ap_study_mcp.server import mcp

os.environ.setdefault("AP_STUDY_CACHE_DIR", "/tmp/ap-study-mcp")
mcp.settings.stateless_http = True
mcp.settings.json_response = True
hosts = {"localhost", "127.0.0.1", "testserver", "ap-study-mcp.vercel.app"}
for key in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    if os.environ.get(key):
        hosts.add(os.environ[key])
mcp.settings.transport_security = TransportSecuritySettings(
    allowed_hosts=[f"{host}:*" for host in hosts] + sorted(hosts),
    allowed_origins=[f"https://{host}" for host in hosts],
)
http_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/")
def health():
    return {"name": "ap-study-mcp", "endpoint": "/mcp", "transport": "streamable-http",
            "access": "public read-only", "exams": 33, "questions": 2640}


app.mount("/", http_app)
