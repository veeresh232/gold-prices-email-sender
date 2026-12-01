from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException

from app.config import get_settings
from app.models import RateReport
from app.scheduler import GoldRateScheduler

settings = get_settings()
logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s - %(message)s")
gold_scheduler = GoldRateScheduler(settings)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    gold_scheduler.start()
    try:
        yield
    finally:
        gold_scheduler.stop()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "timezone": settings.app_timezone,
        "email_enabled": settings.email_enabled,
        "next_runs": [run.isoformat() for run in gold_scheduler.next_runs()],
    }


@app.get("/rates/latest", response_model=RateReport)
async def latest_rates() -> RateReport:
    if gold_scheduler.latest_report is None:
        raise HTTPException(status_code=404, detail="No rate report has been generated yet.")
    return gold_scheduler.latest_report


@app.post("/rates/run", response_model=RateReport)
async def run_rates_now() -> RateReport:
    return await gold_scheduler.run_once(reason="manual API trigger")

