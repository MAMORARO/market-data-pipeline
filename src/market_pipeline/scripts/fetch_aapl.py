import os

import httpx
from dotenv import load_dotenv

load_dotenv()

URL = "https://data.alpaca.markets/v2/stocks/bars"
HEADERS = {
    "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
    "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"],
}
PARAMS = {
    "symbols": "AAPL",
    "timeframe": "1Day",
    "start": "2024-01-01",
    "end": "2024-01-31",
    "adjustment": "all",
    "feed": "iex",
    "limit": 1000,
}

response = httpx.get(URL, headers=HEADERS, params=PARAMS, timeout=30)
print("Status:", response.status_code)
response.raise_for_status()

data = response.json()
for bar in data["bars"]["AAPL"][:5]:
    print(bar)
print("next_page_token:", data.get("next_page_token"))