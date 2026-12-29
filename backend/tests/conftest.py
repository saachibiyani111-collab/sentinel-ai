"""
Shared set-up for the tests.

The tests never use the internet. A stand-in answers in place of the two
Open-Meteo services with the same numbers on every run, and the clock is held
still, so a result does not depend on the day, the hour or the computer.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import live_fetcher  # noqa: E402
import openaq_fetcher  # noqa: E402


# The true time in India while a test runs.
IST_NOW = datetime(2026, 7, 15, 14, 30)

# What the stand-in reports for every hour and every location, in the
# provider's units (micrograms per cubic metre).
#
# Worked out by hand with the CPCB breakpoints:
#   PM2.5 45 -> 75    PM10 80 -> 80    NO2 20 -> 25
#   SO2 6 -> 8        O3 40 -> 40      CO 600 ug/m3 = 0.6 mg/m3 -> 30
# so the base AQI is 80 and PM10 is the dominant pollutant.
CONCENTRATIONS = {
    "pm2_5": 45.0,
    "pm10": 80.0,
    "nitrogen_dioxide": 20.0,
    "sulphur_dioxide": 6.0,
    "ozone": 40.0,
    "carbon_monoxide": 600.0,
}
BASE_AQI = 80


class Reply:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class Provider:
    """Stand-in for Open-Meteo. A test changes its settings to set a scene."""

    def __init__(self):
        self.calls = []              # every address that was asked for
        self.down = False            # True: every request fails like a dead connection
        self.data_age_hours = 0.5    # how old the newest model hour is
        self.missing = set()         # fields left empty, e.g. {"pm2_5", "pm10"}

    @property
    def air_quality_calls(self):
        return sum("air-quality-api" in url for url in self.calls)

    def get(self, url, params=None, timeout=None, **kwargs):
        self.calls.append(url)

        if self.down:
            raise requests.exceptions.ConnectionError("stand-in: provider is down")

        if "air-quality-api.open-meteo.com" in url:
            hours = int(params["past_hours"])
            latest = (IST_NOW - timedelta(hours=self.data_age_hours)).replace(minute=0)
            times = [
                (latest - timedelta(hours=hours - 1 - i)).strftime("%Y-%m-%dT%H:%M")
                for i in range(hours)
            ]
            hourly = {"time": times}
            for field, value in CONCENTRATIONS.items():
                hourly[field] = [None if field in self.missing else value] * hours
            return Reply({
                "latitude": 18.4,
                "longitude": 74.0,
                "elevation": 560.0,
                "hourly": hourly,
            })

        if "api.open-meteo.com" in url:
            return Reply({
                "current": {"wind_direction_10m": 290, "wind_speed_10m": 9.4}
            })

        raise AssertionError(f"a test tried to reach the internet: {url}")


class Clock:
    """The server's own clock, as hours ahead of Indian time (-5.5 = UTC)."""

    server_hours_ahead_of_india = 0.0


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    stand_in = Provider()
    monkeypatch.setattr(requests, "get", stand_in.get)
    monkeypatch.setattr(openaq_fetcher, "OPENAQ_API_KEY", None)
    live_fetcher.clear_cache()
    yield stand_in
    live_fetcher.clear_cache()


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    settings = Clock()

    class HeldDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                # what a bare datetime.now() gives on that server
                local = IST_NOW + timedelta(hours=settings.server_hours_ahead_of_india)
                return cls(local.year, local.month, local.day, local.hour, local.minute)
            utc = (IST_NOW - timedelta(hours=5, minutes=30)).replace(tzinfo=timezone.utc)
            there = utc.astimezone(tz)
            return cls(there.year, there.month, there.day, there.hour, there.minute, tzinfo=there.tzinfo)

    monkeypatch.setattr(live_fetcher, "datetime", HeldDateTime)
    return settings


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    import main

    return TestClient(main.app)
