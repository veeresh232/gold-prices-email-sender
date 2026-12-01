from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from bs4 import BeautifulSoup

from app.models import GoldRate

MONEY_PATTERN = re.compile(r"(?:₹|Rs\.?|INR)?\s*([0-9][0-9,]*(?:\.\d+)?)", re.IGNORECASE)
PURITY_PATTERN = re.compile(r"\b(18|22|24)\s*(?:karat|carat|kt|k)?\b", re.IGNORECASE)


def parse_money(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float | Decimal):
        amount = Decimal(str(value))
    else:
        text = str(value).replace("\xa0", " ")
        match = MONEY_PATTERN.search(text)
        if not match:
            return None
        amount = Decimal(match.group(1).replace(",", ""))
    if amount <= 0:
        return None
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalize_per_gram(amount: Decimal, purity: str) -> Decimal:
    purity_upper = purity.upper()
    if "SILVER" in purity_upper:
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if amount >= Decimal("50000"):
        amount = amount / Decimal("10")
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def infer_purity(label: str) -> str | None:
    lower = label.lower()
    if "silver" in lower:
        return "Silver"
    match = PURITY_PATTERN.search(label)
    if match:
        return f"{match.group(1)}K"
    return None


def soup_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text(" ", strip=True)


def extract_rates_from_text(
    *,
    text: str,
    source: str,
    source_url: str,
    captured_at: datetime,
    city: str | None = None,
    state: str | None = None,
    note: str | None = None,
) -> list[GoldRate]:
    without_hallmarks = re.sub(r"\((?:916|999|750)\)", "", text.replace("\xa0", " "), flags=re.IGNORECASE)
    normalized = re.sub(r"\s+", " ", without_hallmarks)
    patterns = [
        re.compile(
            r"(?P<label>(?:online\s+)?(?:gold\s*)?(?:18|22|24)\s*(?:karat|carat|kt|k)(?:\s*/\s*1\s*g)?|silver(?:\s+rate)?)"
            r"[^₹0-9]{0,80}(?P<amount>₹?\s*[0-9][0-9,]*(?:\.\d+)?)",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?P<amount>₹?\s*[0-9][0-9,]*(?:\.\d+)?)"
            r"[^a-zA-Z0-9]{0,40}(?P<label>(?:18|22|24)\s*(?:karat|carat|kt|k)|silver)",
            re.IGNORECASE,
        ),
    ]
    by_purity: dict[str, GoldRate] = {}
    for pattern in patterns:
        for match in pattern.finditer(normalized):
            label = match.group("label")
            purity = infer_purity(label)
            amount = parse_money(match.group("amount"))
            if not purity or amount is None:
                continue
            if purity != "Silver" and amount < Decimal("1000"):
                continue
            per_gram = normalize_per_gram(amount, purity)
            by_purity.setdefault(
                purity,
                GoldRate(
                    source=source,
                    purity=purity,
                    rate_per_gram=per_gram,
                    city=city,
                    state=state,
                    captured_at=captured_at,
                    source_url=source_url,
                    note=note,
                ),
            )
    return sorted(by_purity.values(), key=rate_sort_key)


def extract_rates_from_json(
    *,
    payload: Any,
    source: str,
    source_url: str,
    captured_at: datetime,
    city: str | None = None,
    state: str | None = None,
    note: str | None = None,
) -> list[GoldRate]:
    candidates: list[tuple[str, Decimal]] = []

    def walk(value: Any, path: tuple[str, ...] = ()) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, (*path, str(key)))
            return
        if isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, (*path, str(index)))
            return

        label = " ".join(path + (str(value),))
        purity = infer_purity(label)
        amount = parse_money(value)
        if purity and amount is not None:
            candidates.append((purity, amount))
            return

        if isinstance(value, str) and ("<" in value or "₹" in value or "gold" in value.lower()):
            for rate in extract_rates_from_text(
                text=soup_text(value),
                source=source,
                source_url=source_url,
                captured_at=captured_at,
                city=city,
                state=state,
                note=note,
            ):
                candidates.append((rate.purity, rate.rate_per_gram))

    walk(payload)

    by_purity: dict[str, GoldRate] = {}
    for purity, amount in candidates:
        by_purity.setdefault(
            purity,
            GoldRate(
                source=source,
                purity=purity,
                rate_per_gram=normalize_per_gram(amount, purity),
                city=city,
                state=state,
                captured_at=captured_at,
                source_url=source_url,
                note=note,
            ),
        )
    return sorted(by_purity.values(), key=rate_sort_key)


def only_gold_rates(rates: Iterable[GoldRate]) -> list[GoldRate]:
    return [rate for rate in rates if rate.purity != "Silver"]


def rate_sort_key(rate: GoldRate) -> tuple[int, str]:
    order = {"24K": 0, "22K": 1, "18K": 2, "Silver": 3}
    return (order.get(rate.purity, 99), rate.purity)
