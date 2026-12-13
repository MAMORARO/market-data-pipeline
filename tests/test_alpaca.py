from datetime import date

import httpx
import pytest
import respx
from tenacity import wait_none

from market_pipeline.clients import alpaca

BAR_1 = {"o": 1, "h": 2, "l": 1, "c": 2, "v": 10, "t": "2024-01-02T05:00:00Z"}
BAR_2 = {"o": 2, "h": 3, "l": 2, "c": 3, "v": 20, "t": "2024-01-03T05:00:00Z"}
ARGS = ("AAPL", date(2024, 1, 1), date(2024, 1, 31))


@pytest.fixture(autouse=True)
def fast_and_keyed(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "test-key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "test-secret")
    monkeypatch.setattr(alpaca._get_page.retry, "wait", wait_none())


@respx.mock
def test_follows_next_page_token():
    route = respx.get(alpaca.BARS_URL).mock(
        side_effect=[
            httpx.Response(200, json={"bars": {"AAPL": [BAR_1]}, "next_page_token": "p2"}),
            httpx.Response(200, json={"bars": {"AAPL": [BAR_2]}, "next_page_token": None}),
        ]
    )
    bars = alpaca.fetch_bars(*ARGS)
    assert bars == [BAR_1, BAR_2]
    assert route.call_count == 2
    assert route.calls[1].request.url.params["page_token"] == "p2"


@respx.mock
def test_retries_on_server_errors():
    route = respx.get(alpaca.BARS_URL).mock(
        side_effect=[
            httpx.Response(500),
            httpx.Response(500),
            httpx.Response(200, json={"bars": {"AAPL": [BAR_1]}, "next_page_token": None}),
        ]
    )
    assert alpaca.fetch_bars(*ARGS) == [BAR_1]
    assert route.call_count == 3


@respx.mock
def test_does_not_retry_bad_credentials():
    route = respx.get(alpaca.BARS_URL).mock(return_value=httpx.Response(401))
    with pytest.raises(httpx.HTTPStatusError):
        alpaca.fetch_bars(*ARGS)
    assert route.call_count == 1


@respx.mock
def test_empty_response_returns_no_bars():
    respx.get(alpaca.BARS_URL).mock(
        return_value=httpx.Response(200, json={"bars": None, "next_page_token": None})
    )
    assert alpaca.fetch_bars(*ARGS) == []
