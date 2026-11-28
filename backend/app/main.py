"""FastAPI application entry point for InvoiceIQ."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import check_db, engine, init_db
from app.schemas import HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Run synchronous init_db in a thread so we don't block the event loop
    # (important when connecting to slow/cold-start databases like Neon)
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, init_db)
    yield


app = FastAPI(title="InvoiceIQ API", version="0.1.0", lifespan=lifespan)


@app.get("/api/health", response_model=HealthResponse)
def health() -> JSONResponse:
    db_ok = check_db()
    dialect = engine.dialect.name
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
