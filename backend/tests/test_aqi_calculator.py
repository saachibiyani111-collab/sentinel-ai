"""The CPCB breakpoint arithmetic."""

import pytest

from aqi_calculator import calculate_aqi, category, sub_index


@pytest.mark.parametrize("pollutant, concentration, expected", [
    # the ends of each PM2.5 band, from the CPCB table
    ("PM2.5", 0, 0), ("PM2.5", 30, 50), ("PM2.5", 31, 51), ("PM2.5", 60, 100),
    ("PM2.5", 61, 101), ("PM2.5", 90, 200), ("PM2.5", 120, 300), ("PM2.5", 250, 400),
    # inside a band: 51 + (100 - 51) / (60 - 31) * (45 - 31) = 74.66
    ("PM2.5", 45, 75),
    ("PM10", 50, 50), ("PM10", 80, 80), ("PM10", 100, 100), ("PM10", 250, 200), ("PM10", 350, 300),
    ("NO2", 20, 25), ("NO2", 40, 50), ("NO2", 80, 100),
    ("SO2", 40, 50), ("SO2", 380, 200),
    ("OZONE", 50, 50), ("OZONE", 168, 200),
    # CO is in mg/m3 and keeps one decimal place
    ("CO", 0.6, 30), ("CO", 1.0, 50), ("CO", 2.0, 100), ("CO", 10.0, 200),
])
def test_sub_index_follows_the_cpcb_table(pollutant, concentration, expected):
    assert sub_index(pollutant, concentration) == expected


def test_a_model_value_between_two_bands_is_not_lost():
    # 30.6 lies between the labels "30" and "31" of the table
    assert sub_index("PM2.5", 30.6) == 51


def test_values_above_the_table_stop_at_500():
    assert sub_index("PM2.5", 900) == 500
    assert sub_index("PM10", 5000) == 500


@pytest.mark.parametrize("bad", [None, "abc", float("nan"), float("inf"), -1])
def test_a_bad_reading_gives_no_sub_index(bad):
    assert sub_index("PM2.5", bad) is None


def test_an_unknown_pollutant_gives_no_sub_index():
    assert sub_index("PM1", 10) is None


@pytest.mark.parametrize("aqi, expected", [
    (0, "Good"), (50, "Good"), (50.1, "Satisfactory"), (100, "Satisfactory"),
    (100.5, "Moderate"), (200, "Moderate"), (201, "Poor"), (300, "Poor"),
    (301, "Very Poor"), (400, "Very Poor"), (401, "Severe"), (500, "Severe"),
    (None, "Unknown"), (-5, "Unknown"), ("x", "Unknown"),
])
def test_category_boundaries(aqi, expected):
    assert category(aqi) == expected


def test_the_aqi_is_the_worst_sub_index():
    result = calculate_aqi({"PM2.5": 45, "PM10": 80, "NO2": 20, "SO2": 6, "OZONE": 40, "CO": 0.6})
    assert result["sub_indices"] == {"PM2.5": 75, "PM10": 80, "NO2": 25, "SO2": 8, "OZONE": 40, "CO": 30}
    assert result["aqi"] == 80
    assert result["dominant"] == "PM10"
    assert result["category"] == "Satisfactory"
    assert result["sufficient_data"] is True


def test_three_pollutants_are_needed_and_one_must_be_particulate():
    two = calculate_aqi({"PM2.5": 45, "PM10": 80})
    assert two["aqi"] is None and two["sufficient_data"] is False

    no_dust = calculate_aqi({"NO2": 20, "SO2": 6, "OZONE": 40, "CO": 0.6})
    assert no_dust["aqi"] is None and no_dust["has_pm"] is False

    enough = calculate_aqi({"PM10": 80, "NO2": 20, "SO2": 6})
    assert enough["aqi"] == 80
