from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Settings
from app.emailer import build_email_subject
from app.models import RateReport


def test_email_subject_includes_seconds_timestamp():
    report = RateReport(
        generated_at=datetime(2026, 9, 15, 10, 30, 45, tzinfo=ZoneInfo("Asia/Kolkata")),
        timezone="Asia/Kolkata",
        results=[],
    )
    subject = build_email_subject(report, Settings())
    assert subject == "Gold rates in INR per gram | 2026-09-15 10:30:45 IST"

