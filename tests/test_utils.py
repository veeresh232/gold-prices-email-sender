from datetime import datetime
from zoneinfo import ZoneInfo

from app.gold_rates.utils import extract_rates_from_text, infer_purity, normalize_per_gram, parse_money


def test_parse_money_handles_rupee_and_commas():
    assert str(parse_money("₹13,999.00/g")) == "13999.00"


def test_normalize_divides_ten_gram_gold_rates():
    assert str(normalize_per_gram(parse_money("₹1,39,990"), "22K")) == "13999.00"


def test_infer_purity():
    assert infer_purity("Online 22 KT (916)") == "22K"
    assert infer_purity("Silver Rate") == "Silver"


def test_extract_rates_from_text():
    rates = extract_rates_from_text(
        text="Online 22 KT (916) per gram ₹13,999.00 Online 24 KT (999) per gram ₹15,409.00",
        source="Example",
        source_url="https://example.com",
        captured_at=datetime.now(ZoneInfo("Asia/Kolkata")),
    )
    assert [(rate.purity, str(rate.rate_per_gram)) for rate in rates] == [
        ("24K", "15409.00"),
        ("22K", "13999.00"),
    ]

