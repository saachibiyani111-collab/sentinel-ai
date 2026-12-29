# Sentinel AI

[![checks](https://github.com/saachibiyani111-collab/sentinel-ai/actions/workflows/checks.yml/badge.svg)](https://github.com/saachibiyani111-collab/sentinel-ai/actions/workflows/checks.yml)

From air-quality monitoring to intervention, for Pune.

Sentinel AI is a decision-support dashboard. It shows a modeled AQI on the CPCB scale for eight Pune localities. For each one it gives a health advisory in English and Marathi and a ranked list of enforcement actions, and a simulator shows what a cut in road dust, traffic or another source would do to the pollution burden.

It was built by a team of two for the ET AI Hackathon 2.0 (problem statement 5), June to July 2026.

## What it does

- **Map of Pune** with a pin for each of the eight localities, coloured by AQI category.
- **Ward card.** The AQI, the six pollutants behind it, how old the data is, a citizen health advisory in English and Marathi, and enforcement priorities with the reason for each.
- **Intervention simulator.** Five sliders (traffic, road dust, construction, industry, domestic and commercial fuel). It reports how much of the source-weighted particulate burden the chosen cuts would remove.
- **An API** behind all of it, with the method and the limits written into every answer.

## What the numbers are, and what they are not

The project is strict about this, in the code and on the screen.

| What you see | What it is | What it is not |
|---|---|---|
| AQI on the map | Six pollutants from the CAMS global atmospheric model (read through Open-Meteo), averaged over the CPCB time windows, turned into an AQI with the CPCB breakpoint table, then multiplied by a factor for that locality | A reading from a monitoring station, or an official CPCB AQI |
| Observed PM2.5 and PM10 | The latest raw readings from real monitoring stations, read through OpenAQ. They are in the API; the dashboard does not show them yet | An AQI. They are not converted, and not assigned to wards |
| Scenario result | The share of the source-weighted particulate burden that the chosen cuts would remove | A forecast of the AQI after the intervention |
| Enforcement priorities | The five levers ranked by that same share at an equal 50 % cut. The current AQI decides only the urgency | Proof of which source is causing the pollution |
| Local screening leads | Six known industrial, construction and quarry areas, scored by distance and by whether the wind is blowing from them | Source apportionment |

When evidence is missing, the API says `null`, never `0`.

## How the AQI is worked out

```mermaid
flowchart LR
    OM[Open-Meteo<br/>CAMS global model] --> LF[live_fetcher.py<br/>time windows, freshness]
    LF --> AC[aqi_calculator.py<br/>CPCB breakpoints]
    AC --> WB[ward_bias.py<br/>locality factor]
    WB --> API[FastAPI]
    OA[OpenAQ stations] --> OF[openaq_fetcher.py] --> API
    API --> ADV[advisory.py<br/>English and Marathi]
    API --> INT[intervention.py<br/>scenarios]
    API --> ENF[enforcement.py<br/>root_cause.py<br/>spatial_evidence.py]
    ADV --> UI[Next.js dashboard]
    INT --> UI
    ENF --> UI
```

1. For each locality the backend asks Open-Meteo for the last 27 hourly values of PM2.5, PM10, NO2, SO2, O3 and CO from the CAMS global model.
2. If the newest model hour is more than 3 hours old, the locality is marked unavailable. Old data is never shown as current. The check uses Indian time whatever time zone the server is in.
3. Each pollutant is averaged over its CPCB window: 24 hours for PM2.5, PM10, NO2 and SO2, and 8 hours for O3 and CO. A window with fewer than three quarters of its hours is not used.
4. Each average becomes a sub-index through the CPCB breakpoint table. The largest sub-index is the base AQI. At least three pollutants are needed, and one of them must be PM2.5 or PM10.
5. The base AQI is multiplied by the locality's factor.

A worked example, the one the tests use:

| Pollutant | Average | Sub-index |
|---|---|---|
| PM2.5 | 45 µg/m³ | 75 |
| PM10 | 80 µg/m³ | **80** |
| NO2 | 20 µg/m³ | 25 |
| SO2 | 6 µg/m³ | 8 |
| O3 | 40 µg/m³ | 40 |
| CO | 0.6 mg/m³ | 30 |

The base AQI is 80 and PM10 is the dominant pollutant. Hadapsar has the factor 0.837, so it shows 80 × 0.837 = 67.0, Satisfactory. Shivajinagar has 1.54, so it shows 123.2, Moderate.

### Why there is a factor

The cells of the CAMS global model are about 40 km wide. All of Pune falls into one or two cells, so without a correction every locality would show almost the same AQI. The factor comes from past readings of eight CPCB stations: the station's mean AQI divided by the city's mean over the hours when both reported (`backend/ward_bias_factors.json`).

| Locality | Factor |
|---|---|
| Revenue Colony Shivajinagar | 1.540 |
| Mhada Colony | 0.977 |
| Bhosari | 0.965 |
| Transport Nagar Nigdi | 0.886 |
| Hadapsar | 0.837 |
| MIT Kothrud | 0.783 |
| Savitribai Phule University | 0.739 |
| Katraj Dairy | 0.673 |

The factor is applied only to the final AQI, never to a pollutant or a sub-index. It is an estimate: a place that was usually above the city mean in the past is assumed to be above it now.

## The scenario model

Each source has a weight. A scenario is the sum of weight × assumed cut.

| Source | Weight |
|---|---|
| Road dust | 61 % |
| Vehicles | 18 % |
| Domestic fuel | 7.5 % |
| Other | 4.75 % |
| Construction | 4.5 % |
| Hotels and bakeries | 3 % |
| Industry | 1.25 % |

Example: cutting road dust by 50 % and traffic by 30 % removes 0.61 × 50 + 0.18 × 30 = 35.9 % of the burden, so the remaining burden index is 64.1 out of 100.

The weights come from a Pune emission-inventory and source-apportionment study (MPCB). The exact basis of each figure has not been re-checked against the report, so they are used only as relative weights. Every locality uses the same city-level weights, because there is no defensible ward-level split. The model is first-order: no dispersion, no chemistry, no weather.

## Run it

You need Python (it is tested with 3.13) and Node.js 20 or newer (tested with 22). The modeled AQI needs no API key.

**Backend** (PowerShell, from the project folder):

```powershell
cd backend
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

It runs at <http://localhost:8000>. The interactive API page is at <http://localhost:8000/docs>. On macOS or Linux, activate with `source venv/bin/activate`.

**Dashboard** (a second terminal):

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>. The dashboard expects the backend on port 8000. To use another address, set `NEXT_PUBLIC_BACKEND_URL` before `npm run dev`.

**Optional keys.** Copy `backend/.env.example` to `backend/.env` and fill in what you need. `OPENAQ_API_KEY` switches on the observed-station endpoint. `.env` is never committed, and no key belongs in a code file.

## The API

| Endpoint | What it returns |
|---|---|
| `GET /health` | A status line |
| `GET /api/aqi/pune` | The modeled AQI, pollutants, freshness and method for all eight localities |
| `GET /api/aqi/wards` | The eight localities and their coordinates |
| `GET /api/aqi/observed` | Latest PM2.5 and PM10 from monitoring stations within 25 km of Pune (needs `OPENAQ_API_KEY`) |
| `GET /api/interventions` | The five scenario levers |
| `GET /api/sources/{ward}` | The source weights |
| `POST /api/simulate` | A scenario for one locality |
| `POST /api/simulate/all` | The same scenario for every locality |
| `GET /api/enforce/{ward}` | Ranked enforcement actions, urgency, local screening leads and the wind used |
| `GET /api/advisory/{ward}`, `GET /api/advisory` | The health advisory in English and Marathi |
| `GET /api/model-info` | The methods and their limits |

If Open-Meteo cannot be reached or its data is stale, the map endpoint still answers (with nothing marked available), and the advisory, enforcement and scenario endpoints answer 503 with the reason. They never answer with old numbers.

The backend keeps a complete answer from Open-Meteo for five minutes, because the model changes once an hour. Without that, opening one ward card asked the provider 25 times.

## How it is checked

| Command | What it checks | Size |
|---|---|---|
| `python -m pytest` in `backend/` | The CPCB breakpoint arithmetic, the time windows, the freshness check on servers in four time zones, the five-minute store of answers, every endpoint including bad input and a dead provider, and that no key is written into the code | 100 tests, no internet and no keys needed |
| `npm run lint`, `npx tsc --noEmit`, `npm run build` in `frontend/` | Lint rules, types, and that the dashboard builds for production | |

To run the backend tests, install the test tools first: `pip install -r requirements-dev.txt`.

Both run on GitHub for every push (the badge at the top).

The tests use a stand-in for Open-Meteo that returns the same numbers every time. They show that the arithmetic and the rules are right. They do not contact the live services, so they do not show that those are up.

## Offline experiments (`ML/`)

These are not part of the running product. Install their packages with `pip install -r ML/requirements.txt` and run them from the project folder.

- **`ML/train_forecast.py`** trains an XGBoost model to estimate the PM2.5 value of an hour from the hour before, the same hour a day earlier, and the other pollutants of that same hour. On the last 20 % of the 2024 file (23 October to 31 December, 1,598 hours) it scores R² 0.76 with a mean error of 26.6. The plain guess "the same as one hour ago" scores R² 0.92 with a mean error of 13.0 on the same hours. So the model does not beat the simplest baseline, and the dashboard does not use it. The script prints both scores.
- **`ML/aqi_fetcher.py`** adds an AQI column to `data/2024_hourly_data.csv` and writes `data/pune_aqi_computed.csv`.
- **`backend/analyze_history.py`** compares each station's past AQI with the other stations at the same hour and writes `backend/historical_spatial_factors.json`. The station history files it reads are not in this repository.

## Known limits and open questions

- The AQI is modeled, on a coarse grid, and corrected with a historical factor. It can differ from what a station in that locality reports.
- `backend/ward_bias_factors.json`, the factor file the app uses, was produced by an earlier version of `analyze_history.py` (mean ratio). The current version uses a stricter leave-one-out median and writes a different file, which the app does not use yet.
- The units of `data/2024_hourly_data.csv` need to be confirmed against its source. The values look like CPCB sub-indices, not concentrations: PM2.5 is larger than PM10 in 24 % of the rows, and both stop at exactly 500. `ML/aqi_fetcher.py` treats them as concentrations, so if they are sub-indices, the AQI column in `data/pune_aqi_computed.csv` is too high. Neither file is used by the running product.
- The source weights are city-level and their basis has not been re-checked (see above).
- The six local sources and their strength values in `root_cause.py` are a hand-made list, labelled as heuristic in the code.
- The dashboard is laid out for a laptop screen. On a phone the simulator panel covers the map.
- There is no forecast in the product.

## Files

| Path | What it holds |
|---|---|
| `backend/main.py` | The FastAPI app |
| `backend/api/` | The map and observed-station endpoints |
| `backend/live_fetcher.py` | Reads Open-Meteo, averages, checks freshness, keeps the answer for five minutes |
| `backend/aqi_calculator.py` | The CPCB breakpoint tables and the AQI rule |
| `backend/ward_bias.py`, `ward_bias_factors.json` | The locality factors |
| `backend/intervention.py`, `intervention_api.py` | The scenario model and its endpoints |
| `backend/enforcement.py`, `root_cause.py`, `spatial_evidence.py` | Enforcement ranking, local source screening, and how evidence is labelled |
| `backend/advisory.py` | Health advisories in English and Marathi |
| `backend/openaq_fetcher.py` | Observed station readings |
| `backend/ward_live.py` | An alternative ward source (WAQI stations). Not wired into the API |
| `backend/scripts/` | Two manual comparison scripts (Ambee, OpenAQ). They need keys in `.env` |
| `backend/tests/` | The automated tests |
| `frontend/app/` | The Next.js dashboard: `PuneMap`, `WardCard`, `InterventionPanel`, `DashboardHeader` |
| `ML/`, `data/`, `models/` | The offline experiments, their data and the saved model |

## Data and credits

- Modeled air quality and wind: [Open-Meteo](https://open-meteo.com/), from the Copernicus Atmosphere Monitoring Service (CAMS) global model.
- Observed station readings: [OpenAQ](https://openaq.org/).
- AQI method: the National Air Quality Index breakpoints of the Central Pollution Control Board (CPCB).
- Map: © OpenStreetMap contributors, drawn with MapLibre GL.
- Built with FastAPI, Next.js, React and TypeScript.

This is a prototype for decision support. Its numbers are not official air-quality data.
