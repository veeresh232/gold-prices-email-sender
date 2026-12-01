from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Settings, get_settings
from app.gold_rates.fetchers import fetch_sources
from app.models import RateReport


async def fetch_all_rates(settings: Settings | None = None) -> RateReport:
    settings = settings or get_settings()
    now = datetime.now(ZoneInfo(settings.app_timezone))
    results = await fetch_sources(settings, now)
    return RateReport(generated_at=now, timezone=settings.app_timezone, results=list(results))

