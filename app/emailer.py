from __future__ import annotations

import smtplib
from datetime import datetime
from decimal import Decimal
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from jinja2 import Environment, PackageLoader, select_autoescape

from app.config import Settings
from app.models import FetchStatus, RateReport

jinja_env = Environment(
    loader=PackageLoader("app", "templates"),
    autoescape=select_autoescape(["html", "xml"]),
)


def render_email_html(report: RateReport) -> str:
    template = jinja_env.get_template("gold_rates_email.html")
    return template.render(report=report, format_inr=format_inr, best_22k=best_22k(report))


def render_email_text(report: RateReport) -> str:
    lines = [f"Gold & silver rates generated at {report.generated_at:%d %b %Y, %I:%M %p %Z}", ""]
    for result in report.results:
        if result.status != FetchStatus.SUCCESS:
            lines.append(f"{result.source}: failed - {result.error}")
            continue
        lines.append(result.source)
        for rate in result.rates:
            location = f" ({rate.city or rate.state})" if rate.city or rate.state else ""
            lines.append(f"  {rate.purity}: {format_inr(rate.rate_per_gram)} / gram{location}")
    return "\n".join(lines)


def send_rate_report(report: RateReport, settings: Settings) -> str | None:
    settings.validate_email_settings()
    if not settings.email_enabled:
        return None

    message = EmailMessage()
    subject = build_email_subject(report, settings)
    message["Subject"] = subject
    message["From"] = settings.smtp_from
    message["To"] = ", ".join(settings.email_to)
    message.set_content(render_email_text(report))
    message.add_alternative(render_email_html(report), subtype="html")

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port) as smtp:
            _login_if_configured(smtp, settings)
            smtp.send_message(message)
        return subject

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.ehlo()
        if settings.smtp_use_tls:
            smtp.starttls()
            smtp.ehlo()
        _login_if_configured(smtp, settings)
        smtp.send_message(message)
    return subject


def _login_if_configured(smtp: smtplib.SMTP, settings: Settings) -> None:
    if settings.smtp_username and settings.smtp_password:
        smtp.login(settings.smtp_username, settings.smtp_password)


def build_email_subject(report: RateReport, settings: Settings) -> str:
    generated = report.generated_at.astimezone(ZoneInfo(settings.app_timezone))
    timestamp = generated.strftime("%Y-%m-%d %H:%M:%S %Z")
    return f"Gold & silver rates in INR per gram | {timestamp}"


def format_inr(amount: Decimal) -> str:
    return f"₹{amount:,.2f}"


def best_22k(report: RateReport) -> tuple[str, Decimal] | None:
    candidates = [
        (rate.source, rate.rate_per_gram)
        for rate in report.successful_rates
        if rate.purity == "22K"
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[1])
