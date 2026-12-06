import os
from datetime import date

import httpx
from dotenv import find_dotenv, load_dotenv
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

load_dotenv(find_dotenv(usecwd=True), encoding="utf-8-sig")

BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status == 429 or status >= 500
    return False


@retry(
    retry=retry_if_exception(_is_retryable),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, max=30),
    reraise=True,
)
def _get_page(client: httpx.Client, params: dict) -> dict:
    response = client.get(BARS_URL, params=params)
    response.raise_for_status()
    return response.json()


def fetch_bars(
    symbol: str,
    start: date,
    end: date,
    adjustment: str = "all",
    feed: str = "iex",
) -> list[dict]:
    headers = {
        "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
        "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"],
    }
    params = {
        "symbols": symbol,
        "timeframe": "1Day",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "adjustment": adjustment,
        "feed": feed,
        "limit": 1000,
    }
    bars: list[dict] = []
    with httpx.Client(headers=headers, timeout=30) as client:
        while True:
            data = _get_page(client, params)
            bars.extend((data.get("bars") or {}).get(symbol, []))
            token = data.get("next_page_token")
            if not token:
                break
            params["page_token"] = token
    return bars
