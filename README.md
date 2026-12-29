# Currentcast — Electricity Demand Forecasting & Research Workspace

Currentcast is a full-stack research workspace for exploring historical German electricity demand, comparing 24-hour-ahead forecasts with baselines, and investigating forecast errors. It combines a **Next.js and TypeScript** interface with **FastAPI**, **SQLite** and a **scikit-learn** forecasting pipeline.

> This is a historical portfolio study, not a live grid-monitoring system. Large forecast errors are not validated incidents. The published model is newly trained on SMARD data and differs from the earlier OPSD-based local study.

---

## 🖥️ Workspace

![Currentcast overview showing historical demand and forecast metrics](docs/workspace.png)

## ✨ Key Features

- **Demand explorer:** inspect hourly load, baseline comparisons, date ranges, demand distributions and weekly rhythms.
- **Forecast lab:** run inference, compare input scenarios, replay rolling forecasts and export CSVs.
- **Error review:** filter residuals, inspect a distribution and save local review notes.
- **Model evaluation:** compare chronological windows, baselines, feature ablations and later 2021 checks.
- **Uncertainty:** compare empirical and quantile intervals, coverage and width.
- **Experiment ledger:** save and restore scenarios in local SQLite.
- **Responsive workspace:** desktop and mobile layouts with keyboard navigation and chart tables.

## 🛠️ Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js App Router, React, TypeScript, Radix UI, Lucide |
| API and persistence | FastAPI, Pydantic, SQLite |
| Forecasting | scikit-learn histogram gradient boosting, pandas, NumPy |
| Testing | pytest, Playwright, TypeScript |
| Local deployment | Node.js, Uvicorn, Docker Compose configuration |

## 📊 Model and Evidence

The model uses hourly load lags of 24, 48 and 168 hours plus UTC calendar features. Four expanding chronological windows compare predictions with daily and weekly baselines. For August–September 2020, the SMARD-trained model's MAE is **1,130.48 MW**, versus **1,478.64 MW** for the weekly baseline. A later March–April 2021 check reports **1,754.55 MW**, versus **2,922.85 MW**. These are exploratory results; the periods and model choices have been inspected, and source revisions and issue-time availability are not verified.

The data is adapted from **Bundesnetzagentur | SMARD.de**, German total grid load (series 410), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Hourly MWh is numerically equivalent to mean MW for the hour; timestamps were converted to UTC. See [data provenance](DATA_PROVENANCE.md) and [SMARD data use](https://www.smard.de/en/datennutzung). The original OPSD-derived dataset and model are not included.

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

## ⚠️ Limitations

- No verified grid-incident labels, weather features or point-in-time source vintages are included.
- Historical results are not guarantees of future performance.
- The default app is a local single-user research demo. Public deployment needs identity, authorization, HTTPS, rate limiting, monitoring and tested backups.
- The landing illustration is AI-generated; local fonts include their SIL Open Font License notices in `static/fonts/`.
