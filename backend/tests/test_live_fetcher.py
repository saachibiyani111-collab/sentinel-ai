"""Fetching, averaging, the freshness check and the short-lived store of answers."""

from datetime import datetime, timedelta

import pytest

import live_fetcher
from conftest import BASE_AQI


def hours_ending(latest, count):
    return [(latest - timedelta(hours=count - 1 - i)).strftime("%Y-%m-%dT%H:%M") for i in range(count)]


# ---------------------------------------------------------------- averaging

def test_the_window_is_the_last_24_hours_by_the_clock():
    latest = datetime(2026, 7, 15, 14, 0)
    times = hours_ending(latest, 27)
    values = [100.0] * 3 + [10.0] * 24          # the three oldest hours lie outside the window
    result = live_fetcher._aggregate_series(values, times, 24, latest)
    assert result["value"] == 10.0
    assert result["api_timesteps_available"] == 24
    assert result["window_start"] == "2026-07-14T15:00:00"


def test_missing_hours_lower_completeness_instead_of_reaching_further_back():
    latest = datetime(2026, 7, 15, 14, 0)
    times = hours_ending(latest, 27)
    values = [100.0] * 3 + [None] * 4 + [10.0] * 20    # 20 of 24 hours present
    result = live_fetcher._aggregate_series(values, times, 24, latest)
    assert result["value"] == 10.0                      # the old 100s are not pulled in
    assert result["api_timesteps_available"] == 20
    assert result["complete_enough"] is True            # 18 of 24 are required


def test_below_three_quarters_complete_there_is_no_average():
    latest = datetime(2026, 7, 15, 14, 0)
    times = hours_ending(latest, 24)
    values = [None] * 7 + [10.0] * 17                   # 17 of 24, one short
    result = live_fetcher._aggregate_series(values, times, 24, latest)
    assert result["value"] is None
    assert result["complete_enough"] is False


def test_hours_after_the_anchor_are_never_used():
    latest = datetime(2026, 7, 15, 14, 0)
    times = hours_ending(latest + timedelta(hours=2), 26)   # two forecast hours at the end
    values = [10.0] * 24 + [999.0, 999.0]
    result = live_fetcher._aggregate_series(values, times, 24, latest)
    assert result["value"] == 10.0


# ---------------------------------------------------------------- one location

def test_a_location_gets_the_base_aqi_times_its_ward_factor():
    rows = {row["name"]: row for row in live_fetcher.get_pune_wards_with_live_aqi()}
    assert len(rows) == 8

    shivajinagar = rows["Revenue Colony Shivajinagar"]
    assert shivajinagar["base_modeled_aqi"] == BASE_AQI
    assert shivajinagar["historical_spatial_factor"] == 1.54
    assert shivajinagar["aqi"] == 123.2                 # 80 x 1.54
    assert shivajinagar["category"] == "Moderate"
    assert shivajinagar["dominant"] == "PM10"

    katraj = rows["Katraj Dairy"]
    assert katraj["aqi"] == 53.8                        # 80 x 0.673
    assert katraj["category"] == "Satisfactory"


def test_the_factor_changes_only_the_final_aqi_never_the_pollutants():
    row = live_fetcher.get_pune_wards_with_live_aqi()[0]
    assert row["pm25"] == 45.0 and row["pm10"] == 80.0
    assert row["co"] == 0.6                             # 600 ug/m3 shown as mg/m3
    assert row["sub_indices"]["PM10"] == 80


def test_every_value_is_labelled_as_modeled_not_measured():
    for row in live_fetcher.get_pune_wards_with_live_aqi():
        assert row["observed"] is False
        assert row["official_cpcb_aqi"] is False
        assert row["value_type"] == "historically_adjusted_modeled_aqi_estimate"


def test_without_particulate_data_there_is_no_aqi(provider):
    provider.missing = {"pm2_5", "pm10"}
    row = live_fetcher.get_pune_wards_with_live_aqi()[0]
    assert row["aqi"] is None
    assert row["is_current_context"] is False


def test_a_dead_provider_gives_empty_rows_not_a_crash(provider):
    provider.down = True
    rows = live_fetcher.get_pune_wards_with_live_aqi()
    assert len(rows) == 8
    assert all(row["aqi"] is None and row["data_available"] is False for row in rows)


# ---------------------------------------------------------------- freshness

SERVERS = [
    pytest.param(0.0, id="server in India"),
    pytest.param(-5.5, id="server on UTC"),
    pytest.param(-10.5, id="server in New York"),
    pytest.param(3.5, id="server in Tokyo"),
]


@pytest.mark.parametrize("hours_ahead", SERVERS)
def test_fresh_data_is_used_wherever_the_server_is(provider, clock, hours_ahead):
    clock.server_hours_ahead_of_india = hours_ahead
    provider.data_age_hours = 0.5
    row = live_fetcher.get_pune_wards_with_live_aqi()[0]
    assert row["data_fresh"] is True
    assert row["data_age_hours"] == 0.5
    assert row["aqi"] is not None


@pytest.mark.parametrize("hours_ahead", SERVERS)
def test_old_data_is_refused_wherever_the_server_is(provider, clock, hours_ahead):
    clock.server_hours_ahead_of_india = hours_ahead
    provider.data_age_hours = 6                         # the limit is 3 hours
    row = live_fetcher.get_pune_wards_with_live_aqi()[0]
    assert row["data_fresh"] is False
    assert row["aqi"] is None
    assert "stale" in row["error"]


# ---------------------------------------------------------------- the store of answers

def test_the_provider_is_asked_once_for_many_requests(provider):
    for _ in range(5):
        live_fetcher.get_pune_wards_with_live_aqi()
    assert provider.air_quality_calls == 8              # one per location, once


def test_callers_get_their_own_copy(provider):
    first = live_fetcher.get_pune_wards_with_live_aqi()
    first[0]["aqi"] = -1
    first[0]["sub_indices"]["PM10"] = -1
    again = live_fetcher.get_pune_wards_with_live_aqi()
    assert again[0]["aqi"] == 123.2
    assert again[0]["sub_indices"]["PM10"] == 80


def test_a_complete_answer_is_kept_for_five_minutes(provider, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(live_fetcher.time, "monotonic", lambda: now[0])
    live_fetcher.get_pune_wards_with_live_aqi()
    now[0] += live_fetcher.CACHE_SECONDS - 1
    live_fetcher.get_pune_wards_with_live_aqi()
    assert provider.air_quality_calls == 8
    now[0] += 2
    live_fetcher.get_pune_wards_with_live_aqi()
    assert provider.air_quality_calls == 16


def test_a_failed_answer_is_tried_again_after_half_a_minute(provider, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(live_fetcher.time, "monotonic", lambda: now[0])
    provider.down = True
    assert live_fetcher.get_pune_wards_with_live_aqi()[0]["aqi"] is None
    provider.down = False
    now[0] += live_fetcher.RETRY_SECONDS - 1
    assert live_fetcher.get_pune_wards_with_live_aqi()[0]["aqi"] is None      # still the kept failure
    now[0] += 2
    assert live_fetcher.get_pune_wards_with_live_aqi()[0]["aqi"] == 123.2


def test_a_fresh_fetch_can_be_forced(provider):
    live_fetcher.get_pune_wards_with_live_aqi()
    live_fetcher.get_pune_wards_with_live_aqi(use_cache=False)
    assert provider.air_quality_calls == 16
