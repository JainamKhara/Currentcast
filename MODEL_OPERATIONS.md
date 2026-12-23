# Model operations notes

Currentcast currently serves a frozen local research artifact; it does not train or retrain automatically and does not provide production monitoring.

`model_registry.py register` makes a content-addressed local copy of a trusted model and the operator-supplied manifest without changing the active artifact. `model_registry.py verify <entry-path>` checks the entry name and file hashes. This proves byte integrity only; it does not independently prove that the supplied manifest describes the model, and it is not an activation or rollback mechanism. Never deserialize untrusted joblib files.

1. Record a candidate's exact source snapshot, code revision, dependency versions, model hash, training cutoff and evaluation protocol before comparing it.
2. Compare against the existing frozen model and both baselines on a later, source-consistent window. Inspect MAE, RMSE, interval coverage and errors by period. Confirm input availability at the forecast issue time.
3. Treat large residuals as forecast errors unless independently validated incident labels exist. Investigate coverage and source shifts rather than assuming a cause.
4. Save the candidate and report separately. Do not overwrite the current artifact until a deliberate promotion decision and rollback plan exist.
5. A production deployment would require an owner, monitored data freshness, model and service health, authenticated access, rate limits, audit logging, backups, incident handling and an explicit rollback procedure. None of these is claimed to be operating here.

These are proposed procedures, not evidence that production retraining or operational alerts are deployed.
