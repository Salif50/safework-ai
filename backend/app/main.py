"""SafeWork AI FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.app.config import (
    ACTIVE_LEARNING_ROOT,
    MAX_BYTES,
    local_origin,
)
from backend.app.database import transaction
from backend.app.routers import analysis, incidents, models, rules, system
from backend.app.worker import (
    LOCK,
    STORAGE,
    cancel_training_job,
    initialize_model,
    jobs,
    restore_saved_model,
    selection,
    training_runners,
)

__all__ = ["ACTIVE_LEARNING_ROOT", "STORAGE", "app", "transaction"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await asyncio.to_thread(restore_saved_model)
    weights, _ = selection()
    if weights.is_file():
        try:
            await asyncio.to_thread(initialize_model)
        except Exception:
            logging.getLogger(__name__).exception(
                "Failed to load configured checkpoint"
            )
    yield
    with LOCK:
        active = tuple(jobs.values())
        running_train = tuple(training_runners.keys())
    for job in active:
        job.stop.set()
    for job in active:
        await asyncio.to_thread(job.finished.wait, 15)
    for train_id in running_train:
        await asyncio.to_thread(cancel_training_job, train_id)


app = FastAPI(title="SafeWork AI", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"],
)


@app.middleware("http")
async def protect_local_requests(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"} and not local_origin(
        request.headers.get("origin"), request.headers.get("host", "")
    ):
        return JSONResponse(
            {"detail": "Origine de requête non autorisée."}, status_code=403
        )
    if request.method == "POST" and request.url.path in {
        "/api/v1/analysis/images",
        "/api/v1/analysis/images/batch",
        "/api/v1/analysis/videos",
    }:
        length = request.headers.get("content-length")
        if length is None or not length.isdecimal():
            return JSONResponse(
                {"detail": "Longueur de fichier requise."}, status_code=411
            )
        limit = (
            MAX_BYTES * 4
            if request.url.path == "/api/v1/analysis/images/batch"
            else MAX_BYTES
        )
        if int(length) > limit + 1024 * 1024:
            return JSONResponse({"detail": "Fichier trop volumineux."}, status_code=413)
    return await call_next(request)


@app.exception_handler(OperationalError)
async def unavailable(_request, _error):
    return JSONResponse({"detail": "PostgreSQL indisponible."}, status_code=503)


api = APIRouter(prefix="/api/v1")
api.include_router(system.router)
api.include_router(models.router)
api.include_router(rules.router)
api.include_router(analysis.router)
api.include_router(incidents.router)

app.include_router(api)
