from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Awaitable, Callable

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from app.gold_rates.utils import (
    extract_rates_from_json,
    extract_rates_from_text,
    infer_purity,
    only_gold_rates,
    parse_money,
    soup_text,
)
from app.models import FetchStatus, GoldRate, SourceResult

Fetcher = Callable[[httpx.AsyncClient, datetime], Awaitable[SourceResult]]

DEFAULT_HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "accept-language": "en-US,en;q=0.9",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
}


async def fetch_kalyan(client: httpx.AsyncClient, captured_at: datetime) -> SourceResult:
    source = "Kalyan Jewellers"
    url = "https://www.kalyanjewellers.net/kalyan_gold_rates/ajax/get_rate"
    try:
        response = await client.post(
            url,
            headers={
                **DEFAULT_HEADERS,
                "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                "origin": "https://www.kalyanjewellers.net",
                "referer": "https://www.kalyanjewellers.net/gold-rate/Gold-Rate-Today",
                "x-requested-with": "XMLHttpRequest",
            },
            data={"countryId": "1", "stateId": "8", "cityId": "40"},
        )
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if "json" in content_type:
            rates = extract_rates_from_json(
                payload=response.json(),
                source=source,
                source_url=url,
                captured_at=captured_at,
                city="Chennai",
                state="Tamil Nadu",
            )
        else:
            rates = extract_rates_from_text(
                text=soup_text(response.text),
                source=source,
                source_url=url,
                captured_at=captured_at,
                city="Chennai",
                state="Tamil Nadu",
            )
        return _successful_result(source, url, only_gold_rates(rates))
    except Exception as exc:
        return _failed_result(source, url, exc)


async def fetch_grt(client: httpx.AsyncClient, captured_at: datetime) -> SourceResult:
    source = "GRT Jewellers"
    url = "https://www.grtjewels.com/"
    try:
        response = await client.get(url, headers=DEFAULT_HEADERS)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        target = soup.select_one("div.col-12.col-md-6.col-lg-7.top-header-section #dropdown-basic-button1")
        texts = []
        if target:
            texts.append(target.get_text(" ", strip=True))
        header = soup.select_one("div.col-12.col-md-6.col-lg-7.top-header-section")
        if header:
            texts.append(header.get_text(" ", strip=True))
        texts.append(soup.get_text(" ", strip=True))
        rates = extract_rates_from_text(
            text=" ".join(texts),
            source=source,
            source_url=url,
            captured_at=captured_at,
            note="Parsed from the public site header/page text.",
        )
        return _successful_result(source, url, only_gold_rates(rates))
    except Exception as exc:
        return _failed_result(source, url, exc)


async def fetch_bhima(client: httpx.AsyncClient, captured_at: datetime) -> SourceResult:
    source = "Bhima Jewels"
    page_url = "https://www.bhimajewels.com/metal-rate"
    api_url = "https://engine.kartmax.in/api/cart/metal-rates"
    try:
        response = await client.get(
            api_url,
            headers={
                **DEFAULT_HEADERS,
                "accept": "application/json",
                "origin": "https://www.bhimajewels.com",
                "referer": page_url,
            },
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("success"):
            raise RuntimeError(payload.get("message") or "Bhima API did not return rates")

        rates: list[GoldRate] = []
        for item in payload.get("data") or []:
            if not isinstance(item, dict):
                continue
            purity = infer_purity(str(item.get("purity") or ""))
            amount = parse_money(item.get("metal_rate"))
            if purity not in {"18K", "22K", "24K"} or amount is None:
                continue

            store = item.get("get_store") or {}
            store_name = store.get("name") if isinstance(store, dict) else None
            cluster = item.get("cluster_code")
            note_parts = [part for part in (store_name, "Rates include making charges") if part]
            rates.append(
                GoldRate(
                    source=source,
                    purity=purity,
                    rate_per_gram=amount,
                    state=cluster,
                    captured_at=captured_at,
                    source_url=page_url,
                    note="; ".join(note_parts) or None,
                )
            )
        if not rates:
            raise RuntimeError("Bhima API returned no supported gold rates")
        return _successful_result(source, page_url, only_gold_rates(rates))
    except Exception as exc:
        return _failed_result(source, page_url, exc)


async def fetch_lalitha(client: httpx.AsyncClient, captured_at: datetime) -> SourceResult:
    source = "Lalitha Jewellery"
    url = "https://api.lalithaajewellery.com/public/pricings/latest?state_id=fbe51d69-c3ef-466f-a8f4-7c382759e35f"
    try:
        response = await client.get(url, headers={**DEFAULT_HEADERS, "accept": "application/json"})
        response.raise_for_status()
        payload = response.json()
        rates = _extract_lalitha_rates(
            payload=payload,
            source=source,
            source_url=url,
            captured_at=captured_at,
        )
        return _successful_result(source, url, rates)
    except Exception as exc:
        return _failed_result(source, url, exc)


async def fetch_malabar(client: httpx.AsyncClient, captured_at: datetime) -> SourceResult:
    source = "Malabar Gold & Diamonds"
    page_url = "https://www.malabargoldanddiamonds.com/in/pan-india/en/live-gold-rate.html"
    api_url = "https://www.malabargoldanddiamonds.com/graphql-magento"
    query = (
        "query getMetalRate($filter: MetalRateFilterInput) { "
        "getMetalRate(filter: $filter) { "
        "items { entry_date entry_time purity unit rate country state } } }"
    )
    try:
        rates: list[GoldRate] = []
        for metal_type in ("GOLD", "SILVER"):
            response = await client.get(
                api_url,
                params={
                    "query": query,
                    "variables": f'{{"filter":{{"metal_type":"{metal_type}","country":"India"}}}}',
                },
                headers={**DEFAULT_HEADERS, "accept": "application/json", "referer": page_url},
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("errors"):
                raise RuntimeError(str(payload["errors"]))

            items = ((payload.get("data") or {}).get("getMetalRate") or {}).get("items") or []
            for item in items:
                if not isinstance(item, dict):
                    continue
                unit = str(item.get("unit") or "").lower()
                if unit not in {"g", "gram", "grams", "grms"}:
                    continue
                raw_purity = str(item.get("purity") or "")
                if metal_type == "SILVER":
                    if raw_purity != "1000":
                        continue
                    purity = "Silver"
                else:
                    purity = infer_purity(raw_purity)
                    if purity not in {"14K", "18K", "21K", "22K", "24K"}:
                        continue
                amount = parse_money(item.get("rate"))
                if amount is None:
                    continue
                timestamp = " ".join(
                    str(part) for part in (item.get("entry_date"), item.get("entry_time")) if part
                )
                rates.append(
                    GoldRate(
                        source=source,
                        purity=purity,
                        rate_per_gram=amount,
                        state=item.get("state") or None,
                        captured_at=captured_at,
                        source_url=page_url,
                        note=f"Malabar API rate timestamp: {timestamp}" if timestamp else None,
                    )
                )
        return _successful_result(source, page_url, rates)
    except Exception as exc:
        return _failed_result(source, page_url, exc)


async def fetch_sources(settings: Settings, captured_at: datetime) -> list[SourceResult]:
    timeout = httpx.Timeout(settings.http_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        fetchers: tuple[Fetcher, ...] = (
            fetch_kalyan,
            fetch_grt,
            fetch_bhima,
            fetch_lalitha,
            fetch_malabar,
        )
        return await asyncio.gather(*(fetcher(client, captured_at) for fetcher in fetchers))


def _successful_result(source: str, source_url: str, rates: list[GoldRate]) -> SourceResult:
    if not rates:
        return SourceResult(
            source=source,
            status=FetchStatus.FAILED,
            error="No gold rates could be parsed from the source response.",
            source_url=source_url,
        )
    return SourceResult(source=source, status=FetchStatus.SUCCESS, rates=rates, source_url=source_url)


def _failed_result(source: str, source_url: str, exc: Exception) -> SourceResult:
    return SourceResult(source=source, status=FetchStatus.FAILED, error=str(exc), source_url=source_url)


def _extract_lalitha_rates(
    *,
    payload: dict,
    source: str,
    source_url: str,
    captured_at: datetime,
) -> list[GoldRate]:
    data = payload.get("data") or {}
    prices = data.get("prices") or {}
    state = data.get("state_name")
    rates: list[GoldRate] = []
    for key, purity in (("gold_24kt", "24K"), ("gold_22kt", "22K"), ("silver", "Silver")):
        item = prices.get(key)
        if not isinstance(item, dict) or item.get("price") is None:
            continue
        rates.append(
            GoldRate(
                source=source,
                purity=purity,
                rate_per_gram=item["price"],
                state=item.get("state_name") or state,
                captured_at=captured_at,
                source_url=source_url,
                note=f"Lalitha API rate timestamp: {item.get('rate_datetime')}",
            )
        )
    return rates
