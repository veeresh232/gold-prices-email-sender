# Gold Rate Mailer

A Python backend that fetches gold rates in INR per gram from Kalyan, GRT, Bhima, Lalitha, and Malabar Gold & Diamonds. Lalitha and Malabar also provide silver rates. It emails a polished HTML report.

The scheduler sends once when the app starts and then runs daily at **10:00 AM** and **7:00 PM** India time.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with SMTP details and recipients.

For Gmail, use an app password, not your normal Gmail password.

## Run

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Useful endpoints:

- `GET /health`
- `GET /rates/latest`
- `POST /rates/run` fetches rates and sends the email immediately.

## Test Without Sending Email

Set:

```env
EMAIL_ENABLED=false
```

Then run:

```bash
uvicorn app.main:app --reload
```

The app will still fetch and render data, but it will skip SMTP delivery.

## Notes

- Each jeweller fetcher is isolated. If one site is down or changes markup, the email still includes rates from the other sources and marks the failed source clearly.
- Rates are normalized to INR per gram. If a source returns a 10 gram rate, the service divides it by 10.
- Kalyan uses the POST API details supplied in the request.
- Bhima Jewels rates are read from the public JSON endpoint used by its store-wise metal-rates page. The returned store rates are per gram and include making charges.
- GRT is parsed from the homepage/header text and broad page text because the rate is rendered in the visible site header rather than a stable public API.
- Lalitha uses the direct API supplied in the request.
- Lalitha's public pricing API includes a silver price per gram.
- Malabar Gold & Diamonds rates are read from the public GraphQL endpoint used by its live rate page. The fetcher includes supported gold karat rates and its 1000-purity silver rate per gram, with API update timestamps.

