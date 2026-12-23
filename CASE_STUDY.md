# Currentcast: forecasting case study

## Question
Can a model trained on historical hourly load and calendar features improve on simple lag-based forecasts for German electricity demand, and where do its errors and uncertainty become visible?

## Approach
A scikit-learn histogram gradient boosting model uses demand from 24, 48 and 168 hours before each target and UTC hour, weekday and month. Each row is a rolling 24-hour-ahead prediction. Four expanding chronological training periods each precede a validation period and 60-day test period. Same-hour-yesterday and same-hour-last-week forecasts provide baselines. The local FastAPI application serves stored backtests and model inference; an interactive workspace presents observations, evaluation, scenario inputs and local SQLite annotations.

## What the evidence says
In the final August–September 2020 test window, model MAE is 983 MW versus 1,436 MW for the weekly baseline. A separate frozen-model March–April 2021 SMARD cross-source evaluation gives 1,753.80 MW model MAE versus 2,922.85 MW for the weekly baseline, with 85.45% observed coverage for the nominal 90% quantile interval over 1,464 hours. The snapshot and model hashes allow offline reproduction. The evaluation protocol is locally recorded, not independently timestamped or preregistered.

## Limitations and next steps
The sources differ and their overlapping 2020 values are not equivalent. Point-in-time availability, historical revisions and publication delays are unverified. The model has no weather or holiday inputs. Alert flags are large forecast residuals, not labelled incidents; no incident-detection precision or recall is asserted. The application is a local, single-user research demo; it is not a production grid or multi-user service.

Next steps are a prospectively registered same-source evaluation with verifiable issue-time data, independently labelled events if detection quality is to be assessed, and a properly authenticated, monitored deployment if public use is intended. See `README.md` for reproducibility, source links, architecture and detailed caveats.
