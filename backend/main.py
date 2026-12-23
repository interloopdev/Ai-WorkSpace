"""App entry point. Run:  uvicorn backend.main:app --reload
C# comparison: Program.cs (builder, middleware, MapControllers)."""
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import router
from backend.api.tools_routes import router as tools_router
from backend.database import repository

log = logging.getLogger("nexus")
logging.basicConfig(level=logging.INFO)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    repository.init()
    repository.seed_demo_tasks()
    yield


app = FastAPI(title="Nexus AI Workspace", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:8501"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def request_log(request: Request, call_next):
    """Middleware: correlation id + timing (like ASP.NET Core middleware)."""
    rid, start = uuid.uuid4().hex[:8], time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-Id"] = rid
    log.info("%s %s -> %s (%d ms) [%s]", request.method, request.url.path, response.status_code,
             (time.perf_counter() - start) * 1000, rid)
    return response


app.include_router(router)
app.include_router(tools_router, prefix="/api") 
