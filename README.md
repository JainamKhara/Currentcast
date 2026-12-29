# Currentcast — Electricity Demand Forecasting & Research Workspace

Currentcast is a full-stack research workspace for exploring historical German electricity demand, comparing 24-hour-ahead forecasts with baselines, and investigating forecast errors. It combines a **Next.js and TypeScript** interface with **FastAPI**, **SQLite** and a **scikit-learn** forecasting pipeline.

> This is a historical portfolio study, not a live grid-monitoring system. Large forecast errors are not validated incidents. The published model is newly trained on SMARD data and differs from the earlier OPSD-based local study.

---

## 📸 Screenshots

These images are captured from the application running with the included SMARD dataset and model.

### Landing Page

The project home introduces the study, its baselines and the research workspace.

![Currentcast landing page with study introduction and model comparison](docs/screenshots/landing.png)

### Workspace Overview

![Workspace overview showing demand, forecast error and the weekly baseline](docs/screenshots/overview.png)

### Demand Explorer

Filter the historical series, compare the weekly baseline and inspect hourly patterns.

![Demand explorer with historical observations and demand patterns](docs/screenshots/explore.png)

### Forecast Lab

Run a scenario with the saved model and compare its output against the original inputs.

![Forecast lab showing input lags and a computed scenario result](docs/screenshots/forecast.png)

### Error Signals

![Error signals with residual distribution and flagged historical hours](docs/screenshots/signals.png)

### Model Evaluation

Compare chronological windows and baselines, then explore later checks and feature ablations.

![Model evaluation showing forecast baselines and later-period checks](docs/screenshots/models.png)

### Uncertainty and Methodology

![Forecast uncertainty showing interval methods and observed coverage](docs/screenshots/uncertainty.png)

![Data and methodology showing source, processing and model provenance](docs/screenshots/data.png)

### Mobile Workspace

![Mobile view of the Currentcast workspace](docs/screenshots/mobile.png)

---

## ✨ Features

### Data Exploration

- **Historical demand explorer** with 24-hour, seven-day and 30-day views and a selectable end date.
- **Baseline comparison** against the same hour in the previous week.
- **Weekly rhythm and distribution** views for hourly patterns and selected-period percentiles.
- **CSV export** for the displayed observations, forecasts and error flags.

### Forecasting and Experiments

- **24-hour-ahead forecast** using the saved histogram gradient boosting model.
- **Scenario comparison** that applies the same percentage adjustment to the three lag inputs; it is a sensitivity exercise, not a causal estimate.
- **24-hour replay** of rolling forecasts, with a CSV export of the results.
- **Experiment ledger** for saving, restoring and deleting named scenarios in local SQLite.

### Evaluation and Error Analysis

- **Four chronological backtests** compared with same-hour-yesterday and same-hour-last-week baselines.
- **Later 2021 evaluations**, feature ablations and model-artifact hashes for reproducibility.
- **Error signals** with residual distributions, threshold filtering, exports and local review notes.
- **Uncertainty views** comparing empirical and quantile intervals, observed coverage and interval width.
- **Responsive navigation and chart tables** for desktop, mobile and keyboard users.

---

## 🛠️ Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js App Router, React, TypeScript, Radix UI, Lucide |
| API and persistence | FastAPI, Pydantic, SQLite |
| Forecasting | scikit-learn histogram gradient boosting, pandas, NumPy |
| Testing | pytest, Playwright, TypeScript |
| Local deployment | Node.js, Uvicorn, Docker Compose configuration |

---

## 📊 Model and Evidence

The model uses hourly load lags of 24, 48 and 168 hours plus UTC calendar features. Four expanding chronological windows compare predictions with daily and weekly baselines. For August–September 2020, the SMARD-trained model's MAE is **1,130.48 MW**, versus **1,478.64 MW** for the weekly baseline. A later March–April 2021 check reports **1,754.55 MW**, versus **2,922.85 MW**. These are exploratory results; the periods and model choices have been inspected, and source revisions and issue-time availability are not verified.

The data is adapted from **Bundesnetzagentur | SMARD.de**, German total grid load (series 410), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Hourly MWh is numerically equivalent to mean MW for the hour; timestamps were converted to UTC. See [data provenance](DATA_PROVENANCE.md) and [SMARD data use](https://www.smard.de/en/datennutzung). The original OPSD-derived dataset and model are not included.

### How the Forecasting Pipeline Works

1. **Prepare:** align the hourly source data in UTC, check missing or invalid observations and build 24-, 48- and 168-hour lag features.
2. **Train:** fit a histogram gradient boosting model using lagged demand and UTC hour, weekday and month.
3. **Evaluate:** compare the model against daily and weekly baselines on four chronological test windows.
4. **Estimate uncertainty:** calculate validation residual bands and calibrated quantile intervals, then report their observed coverage.
5. **Investigate:** expose historical backtests, model inference and saved reviews through FastAPI and the workspace.

The later-period checks use a frozen model, but neither the historical input vintages nor the time they became available at each forecast issue are verified.

---

## 📁 Repository Structure

```text
Currentcast/
├── next-workspace/       # Next.js workspace and API proxy
├── frontend/             # Research desk source
├── static/               # Landing page, fonts and generated reports
├── data/                 # SMARD training and evaluation snapshots
├── artifacts/            # Trusted trained model and manifest
├── app.py, storage.py    # FastAPI and SQLite
├── train.py              # Chronological training and evaluation
├── evaluate_smard.py     # Reproduce later-period checks
└── tests/                # Python and browser checks
```

## 🚀 Run Locally

### Prerequisites

Install Python **3.14**, Node.js **22**, npm and Git. The included model uses the versions in `requirements.lock`. Only load trusted joblib files; deserializing untrusted files can execute code.

### 1. Clone and start the API

```powershell
git clone https://github.com/JainamKhara/Currentcast.git
cd Currentcast
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock
npm ci
npm run build
.venv\Scripts\python -m uvicorn app:app --port 8765
```

On macOS/Linux, use `python3.14 -m venv .venv`, `.venv/bin/python`, and `.venv/bin/python -m uvicorn app:app --port 8765`. The landing page and API docs are at `http://127.0.0.1:8765/` and `/api/docs`.

### 2. Start the Next.js workspace

In another terminal, from the repository root:

```sh
npm ci --prefix next-workspace
npm run build --prefix next-workspace
npm run start --prefix next-workspace
```

Open `http://127.0.0.1:3001/`. Both services must remain running. Experiments and notes are stored in an ignored local SQLite database.

### 3. Reproduce and test

```powershell
.venv\Scripts\python -m pytest -q
.venv\Scripts\python evaluate_smard.py
npm run typecheck --prefix next-workspace
```

`train.py` retrains and **overwrites** the local model and backtest. Run it only when you intend to replace them. After retraining, regenerate later checks with `evaluate_smard.py` and feature comparisons with `feature_ablation.py`. Fixed-hash fixtures apply to the included artifact; a newly serialized artifact needs a reviewed fixture and evaluation.

Browser workflow scripts in `tests/` use Chrome and should run against an isolated database. Docker Compose is provided for local use but has not yet been validated in a Docker-enabled environment.

---

## 📡 API Endpoints

The local FastAPI service exposes interactive documentation at `http://127.0.0.1:8765/api/docs`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Check the local data, model and database dependencies. |
| `GET` | `/api/backtest` | Retrieve the historical backtest and evaluation summary. |
| `GET` | `/api/observations` | Query historical observations with optional date bounds and pagination. |
| `GET` | `/api/model-info` | Inspect the active model hash and training provenance. |
| `POST` | `/api/forecast` | Run a single forecast using the supplied target time and lag inputs. |
| `POST` | `/api/forecast/batch` | Run up to 24 separate rolling forecasts. |
| `POST` | `/api/scenario` | Compare the forecast with proportionally adjusted lag inputs. |
| `GET`, `POST` | `/api/experiments` | List or save named local scenarios. |
| `DELETE` | `/api/experiments/{id}` | Delete a saved scenario. |
| `GET`, `PUT`, `DELETE` | `/api/reviews` | List, save or delete local error reviews. |

For example, with the API running:

```bash
curl -X POST http://127.0.0.1:8765/api/forecast \
  -H "Content-Type: application/json" \
  -d '{"target_time":"2020-09-30T23:00:00Z","lag24":45000,"lag48":47000,"lag168":46000}'
```

PowerShell users can send the same JSON with `Invoke-RestMethod`; Windows PowerShell's `curl` alias may behave differently from the executable. Forecast times must include a timezone and fall on an exact UTC hour.

## 🧱 Architecture

```text
Next.js workspace ──► Next.js API proxy ──► FastAPI ──► trained model
                                             │
                                             ├──► historical backtest and reports
                                             └──► SQLite experiments and reviews
```

The separate landing page and research desk are served by FastAPI. The Next.js workspace accesses the API through its server-side proxy. The optional bearer token is a local shared token, not an account or authorization system.

---

## ⚠️ Limitations

- No verified grid-incident labels, weather features or point-in-time source vintages are included.
- Historical results are not guarantees of future performance.
- The default app is a local single-user research demo. Public deployment needs identity, authorization, HTTPS, rate limiting, monitoring and tested backups.
- The landing illustration is AI-generated; local fonts include their SIL Open Font License notices in `static/fonts/`.
