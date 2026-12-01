from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import Settings
from app.emailer import send_rate_report
from app.gold_rates import fetch_all_rates
from app.models import RateReport

logger = logging.getLogger(__name__)


class GoldRateScheduler:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.schedule_times = [_parse_schedule_time(value) for value in settings.schedule_times]
        self.latest_report: RateReport | None = None
        self._stop_event = asyncio.Event()
        self._runner_task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._runner_task = asyncio.create_task(self._run_loop())
        asyncio.create_task(self.run_once(reason="startup"))

    async def run_once(self, reason: str = "scheduled") -> RateReport:
        logger.info("Fetching gold rates (%s)", reason)
        report = await fetch_all_rates(self.settings)
        self.latest_report = report
        try:
            subject = await asyncio.to_thread(send_rate_report, report, self.settings)
            if subject:
                logger.info("Gold rate email sent to %s recipient(s): %s", len(self.settings.email_to), subject)
            else:
                logger.info("Gold rate email skipped because EMAIL_ENABLED=false")
        except Exception:
            logger.exception("Gold rate email could not be sent")
        successful = sum(1 for result in report.results if result.status == "success")
        logger.info("Gold rate run finished: %s/%s sources succeeded", successful, len(report.results))
        return report

    def stop(self) -> None:
        self._stop_event.set()
        if self._runner_task:
            self._runner_task.cancel()

    def next_runs(self) -> list[datetime]:
        now = datetime.now(ZoneInfo(self.settings.app_timezone))
        return sorted(_next_datetime_for(now, schedule_time) for schedule_time in self.schedule_times)

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            now = datetime.now(ZoneInfo(self.settings.app_timezone))
            next_run = min(_next_datetime_for(now, schedule_time) for schedule_time in self.schedule_times)
            wait_seconds = max(0, (next_run - now).total_seconds())
            logger.info("Next gold rate run scheduled at %s", next_run.isoformat())
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=wait_seconds)
            except asyncio.TimeoutError:
                await self.run_once()
            except asyncio.CancelledError:
                break


def _parse_schedule_time(value: str) -> time:
    try:
        hour_text, minute_text = value.split(":", maxsplit=1)
        hour = int(hour_text)
        minute = int(minute_text)
    except ValueError as exc:
        raise ValueError(f"Invalid schedule time '{value}'. Expected HH:MM.") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Invalid schedule time '{value}'. Expected 00:00 through 23:59.")
    return time(hour=hour, minute=minute)


def _next_datetime_for(now: datetime, schedule_time: time) -> datetime:
    candidate = now.replace(
        hour=schedule_time.hour,
        minute=schedule_time.minute,
        second=0,
        microsecond=0,
    )
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate
