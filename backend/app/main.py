import json
import logging
import os
import time
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from . import auth, complaints, rag, dashboard, workflow
from .db import db

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="Smart Campus Maintenance System", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
for module in [auth, complaints, rag, dashboard, workflow]:
    app.include_router(module.router)


@app.middleware("http")
async def access(request: Request, call_next):
    start = time.monotonic()
    result = await call_next(request)
    logging.info(
        json.dumps(
            {
                "method": request.method,
                "path": request.url.path,
                "status": result.status_code,
                "elapsed_ms": round((time.monotonic() - start) * 1000),
            }
        )
    )
    result.headers["X-Content-Type-Options"] = "nosniff"
    return result


@app.exception_handler(IntegrityError)
@app.exception_handler(StaleDataError)
async def conflict(request, exc):
    return JSONResponse(
        {"detail": "Record already exists or changed. Refresh and try again."}, 409
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(s=Depends(db)):
    try:
        s.execute(text("SELECT id FROM users LIMIT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable"}, 503)
    return {"status": "ready"}
