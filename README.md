# Currentcast — source review copy

Currentcast is a historical electricity-demand forecasting research project with a Next.js/TypeScript workspace and a FastAPI/SQLite backend. It compares a frozen model against simple baselines and explores forecast-error flags; it does not validate grid incidents or provide live operational forecasts.

**This source-review copy is incomplete and is not ready to publish or run as a release.** It deliberately omits the trained model, original and transformed datasets, generated evaluation reports, imagery, fonts, database, built assets, secrets and CI workflow pending a file-by-file rights and release review. Consequently the app, full tests, Docker configuration and documented historical metrics cannot be reproduced from this copy alone. Do not publish it until the exclusions, remaining source and any third-party assets have been reviewed and publication rights confirmed.

## Architecture

```text
Next.js + React workspace → server-side proxy → FastAPI → trusted local model + SQLite
                                                       ↘ historical backtest data
```

The model uses lagged demand and calendar features; evaluation includes chronological windows and baseline comparisons. See `CASE_STUDY.md`, `EVALUATION_PROTOCOL.md` and `DATA_PROVENANCE.md` for methodology and limitations. The local app's shared token is not multi-user authentication. Public operation requires an appropriate identity provider, authorization, HTTPS, rate limiting, monitoring and backups.

`SOURCE_REVIEW_MANIFEST.json` lists the copied source and its SHA-256 hashes. It is a review inventory, not a licence or secret-scan certificate. This copy does not include the original project's README because that README describes assets omitted here. No project licence has been selected; all rights to the author's source remain reserved unless the owner chooses and applies one.
