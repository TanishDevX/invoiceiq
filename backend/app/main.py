"""FastAPI application entry point for InvoiceIQ."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse

from app.api.admin import router as admin_router
from app.api.dashboard import router as dashboard_router
from app.api.invoices import router as invoices_router
from app.api.meta import router as meta_router
from app.api.samples import router as samples_router
from app.config import settings
from app import database as db
from app.schemas import HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    # If starting up against an empty SQLite database (e.g. demo mode), auto-seed reference data
    if db.engine.dialect.name == "sqlite":
        from app.models import Vendor
        from scripts.seed_db import _seed_reference_data
        with db.SessionLocal() as session:
            if session.query(Vendor).count() == 0:
                _seed_reference_data(session)
    yield


app = FastAPI(title="InvoiceIQ API", version="0.1.0", lifespan=lifespan)


@app.get("/api/health", response_model=HealthResponse)
def health() -> JSONResponse:
    db_ok = db.check_db()
    dialect = db.engine.dialect.name
    llm_configured = bool(settings.GROQ_API_KEY)

    if db_ok:
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "db": "ok",
                "dialect": dialect,
                "llm_configured": llm_configured,
            },
        )
    else:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "db": "error",
                "dialect": dialect,
                "llm_configured": llm_configured,
                "message": "Database is unreachable. Check DATABASE_URL and connectivity.",
            },
        )


# Mount REST API routers
api_router = APIRouter(prefix="/api")
api_router.include_router(invoices_router, tags=["invoices"])
api_router.include_router(samples_router, tags=["samples"])
api_router.include_router(dashboard_router, tags=["dashboard"])
api_router.include_router(admin_router, tags=["admin"])
api_router.include_router(meta_router, tags=["meta"])
app.include_router(api_router)
