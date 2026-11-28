"""One server for the whole app, used when it is put online:  uvicorn server:site

/api/...  is the backend; everything else is the built screens (frontend/dist).
With DEMO_SEED=1 an empty database is filled with made-up demo data when the server starts.
"""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from main import app as api

site = FastAPI(title="Peejay")
site.mount("/api", api)

dist = Path(os.getenv("FRONTEND_DIST") or Path(__file__).resolve().parent.parent / "frontend" / "dist")
if dist.exists():
    site.mount("/", StaticFiles(directory=str(dist), html=True), name="web")

if os.getenv("DEMO_SEED") == "1":
    from demo_data import seed_if_empty
    seed_if_empty()
