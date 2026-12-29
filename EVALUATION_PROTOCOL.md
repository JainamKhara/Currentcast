# Frozen-model later-period evaluation protocol

This describes the replacement SMARD-trained model. Both later periods have been inspected; this is not an independently preregistered evaluation.

- Model: the existing frozen `artifacts/model.joblib` (SHA-256 `af6eac1d382d3dc9c54d850a55f5c861676a2d03d7f1a3da55d7aafe99ba5445`). Do not refit or retune.
- Source: Bundesnetzagentur SMARD hourly DE total grid load, series 410. Target: 2021-03-01 00:00 UTC inclusive through 2021-05-01 00:00 UTC exclusive. A seven-day lookback provides lag inputs.
- Report hourly completeness and MAE/RMSE for the fixed model and same-hour-last-week and same-hour-yesterday baselines. Report empirical quantile-band coverage and mean width. Missing target or required lag means exclusion and must be counted.
- Preserve the downloaded snapshot and hash it. The model artifact is checked against the fixed hash. Score once using these choices; report all results regardless of direction.
- The earlier January–February 2021 SMARD analysis has already been inspected. This later period is a different period, but is not an independently preregistered study; source revisions remain. Historical values are not verified as available at issue time. SMARD hourly MWh is numerically equal to average MW over the hour.
- No incident labels exist. Large errors are not validated anomalies. This evaluation does not measure incident detection.
