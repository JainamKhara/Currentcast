# Data provenance

The training snapshot and two later evaluation snapshots are adapted from **Bundesnetzagentur | SMARD.de**, German total grid load, series 410, hourly. Source: https://www.smard.de/en/datennutzung. SMARD market data is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Transformations: selected the German total-load series, converted timestamps to UTC, sorted and deduplicated observations, and expressed hourly MWh as numerically equivalent average MW. The training snapshot covers 2018-01-01 through 2020-09-30 UTC. Later snapshots include 2021 evaluation windows and lag lookback. `fetch_smard.py` documents acquisition; upstream corrections may change subsequent downloads and hashes.

The included model, backtest and ablation were generated from the SMARD snapshot, SHA-256 `92c04c861fe5b0b4d2ff48c10acba699e09228137b1c40bd4dd20f82d3a1ae6a`. The earlier OPSD-trained model and raw or transformed OPSD dataset are not included.

The data does not establish historical publication times or revisions, and contains no verified incident labels. Evaluations are exploratory and do not establish operational or incident-detection performance. This is provenance and attribution, not legal advice.
