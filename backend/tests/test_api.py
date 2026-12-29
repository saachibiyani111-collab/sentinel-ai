"""Every endpoint, asked the way the dashboard asks."""

import pytest


WARD = "Hadapsar"                   # ward factor 0.837, so its AQI is 80 x 0.837 = 67.0


# ---------------------------------------------------------------- basics

def test_health_and_root(client):
    assert client.get("/health").json() == {"status": "ok", "service": "Sentinel AI", "version": "1.0.0"}
    root = client.get("/").json()
    assert root["status"] == "running"
    assert root["data_layers"]["modeled"]["endpoint"] == "/api/aqi/pune"


def test_the_map_endpoint_returns_eight_modeled_locations(client):
    body = client.get("/api/aqi/pune").json()
    assert body["count"] == 8 and body["available_count"] == 8
    assert body["data_source"]["observed"] is False
    assert body["data_source"]["official_cpcb_observation"] is False
    by_name = {row["name"]: row for row in body["locations"]}
    assert by_name["Revenue Colony Shivajinagar"]["aqi"] == 123.2
    assert by_name[WARD]["aqi"] == 67.0
    assert body["stations"] == body["locations"]          # the older key the dashboard may still read


def test_the_list_of_locations_needs_no_provider(client, provider):
    body = client.get("/api/aqi/wards").json()
    assert body["count"] == 8
    assert provider.calls == []


# ---------------------------------------------------------------- ward names

def test_ward_names_ignore_case_and_spaces(client):
    assert client.get("/api/sources/  hadapsar ").json()["ward"] == "Hadapsar"


@pytest.mark.parametrize("method, path, body", [
    ("get", "/api/sources/Nowhere", None),
    ("get", "/api/enforce/Nowhere", None),
    ("get", "/api/advisory/Nowhere", None),
    ("post", "/api/simulate", {"ward": "Nowhere", "reductions": {}}),
])
def test_an_unknown_ward_is_a_404(client, method, path, body):
    response = client.request(method, path, json=body)
    assert response.status_code == 404


def test_checking_a_ward_name_does_not_ask_the_provider(client, provider):
    client.get("/api/sources/Hadapsar")
    client.get("/api/sources/Nowhere")
    assert provider.calls == []


# ---------------------------------------------------------------- source weights and scenarios

def test_source_weights_add_up_to_100_and_are_labelled_city_level(client):
    body = client.get(f"/api/sources/{WARD}").json()
    assert round(sum(item["weight_pct"] for item in body["source_weights"]), 6) == 100
    assert body["source_weights"][0] == {"source": "road_dust", "weight_pct": 61.0}
    assert body["methodology"]["ward_specific"] is False


def test_a_scenario_is_the_weighted_sum_of_the_assumed_cuts(client):
    body = client.post("/api/simulate", json={
        "ward": WARD,
        "reductions": {"traffic_reduction": 0.3, "road_dust_control": 0.5},
    }).json()
    # road dust 61% x 50% = 30.5, vehicles 18% x 30% = 5.4
    assert body["estimated_burden_reduction_pct"] == 35.9
    assert body["remaining_burden_index"] == 64.1
    assert body["base_aqi"] == 67.0


def test_a_scenario_never_claims_a_future_aqi(client):
    body = client.post("/api/simulate", json={"ward": WARD, "reductions": {"traffic_reduction": 0.3}}).json()
    assert body["new_aqi"] is None and body["aqi_drop"] is None
    assert body["model"]["is_aqi_forecast"] is False


@pytest.mark.parametrize("reductions", [
    {"traffic_reduction": 1.5},         # more than 100 %
    {"traffic_reduction": -0.1},
    {"not_a_lever": 0.2},
    {"traffic_reduction": "a lot"},
])
def test_bad_scenario_input_is_refused(client, reductions):
    response = client.post("/api/simulate", json={"ward": WARD, "reductions": reductions})
    assert response.status_code == 422


def test_one_scenario_for_all_wards(client):
    body = client.post("/api/simulate/all", json={"reductions": {"traffic_reduction": 0.3}}).json()
    assert len(body["wards"]) == 8
    assert all(ward["estimated_burden_reduction_pct"] == 5.4 for ward in body["wards"])
    assert body["summary"]["estimated_burden_reduction_pct"] == 5.4
    assert body["summary"]["future_aqi_predicted"] is False


# ---------------------------------------------------------------- enforcement and advisory

def test_enforcement_ranks_levers_by_potential_and_keeps_missing_evidence_as_missing(client):
    body = client.get(f"/api/enforce/{WARD}").json()
    levers = [item["lever"] for item in body["recommended"]]
    assert levers[0] == "road_dust_control"               # the largest source weight
    potentials = [item["intervention_potential"]["estimated_burden_reduction_pct"] for item in body["recommended"]]
    assert potentials == sorted(potentials, reverse=True)
    top = body["recommended"][0]
    assert top["intervention_potential"]["estimated_burden_reduction_pct"] == 30.5
    assert top["local_evidence"]["available"] is False
    assert top["local_evidence"]["score"] is None         # unknown is not zero
    assert body["methodology"]["causal_source_attribution"] is False


def test_the_two_source_lists_come_in_the_same_order_every_time(client):
    evidence = client.get(f"/api/enforce/{WARD}").json()["methodology"]["spatial_evidence"]
    assert evidence["distributed_sources"] == sorted(evidence["distributed_sources"])
    assert evidence["localised_sources"] == sorted(evidence["localised_sources"])


def test_the_advisory_is_in_english_and_marathi(client):
    body = client.get(f"/api/advisory/{WARD}").json()
    assert body["aqi"] == 67.0
    assert body["category"] == {"en": "Satisfactory", "mr": "समाधानकारक"}
    assert body["advisory"]["en"] and body["advisory"]["mr"]
    assert body["observed"] is False


def test_advisories_for_all_wards(client):
    body = client.get("/api/advisory").json()
    text = str(body)
    assert "Hadapsar" in text and "Katraj Dairy" in text


# ---------------------------------------------------------------- when the data is not there

def test_with_the_provider_down_the_map_answers_and_the_decisions_say_503(client, provider):
    provider.down = True
    pune = client.get("/api/aqi/pune")
    assert pune.status_code == 200 and pune.json()["available_count"] == 0
    assert client.get(f"/api/advisory/{WARD}").status_code == 503
    assert client.get(f"/api/enforce/{WARD}").status_code == 503
    assert client.post("/api/simulate/all", json={"reductions": {"traffic_reduction": 0.3}}).status_code == 503


def test_stale_data_is_not_used_for_advice(client, provider):
    provider.data_age_hours = 6
    assert client.get(f"/api/advisory/{WARD}").status_code == 503
    assert client.get(f"/api/enforce/{WARD}").status_code == 503


def test_observed_stations_without_a_key_say_unavailable(client):
    body = client.get("/api/aqi/observed").json()
    assert body["status"] == "unavailable" and body["count"] == 0
    assert body["data_source"]["aqi_calculated"] is False
    assert "OPENAQ_API_KEY" in body["reason"]


# ---------------------------------------------------------------- load on the provider

def test_opening_two_ward_cards_asks_the_provider_ten_times_not_fifty(client, provider):
    client.get("/api/aqi/pune")                           # the map: 8 air-quality requests
    for ward in ("Hadapsar", "Bhosari"):                  # a card asks for these two
        client.get(f"/api/enforce/{ward}")
        client.get(f"/api/advisory/{ward}")
    assert provider.air_quality_calls == 8
    assert len(provider.calls) == 10                      # plus one wind reading per card
