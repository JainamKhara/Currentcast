"""Score the fixed model on the protocol's later SMARD period; save a reproducible snapshot."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import subprocess
import tempfile
import joblib
import numpy as np
import pandas as pd
from evaluate_holdout import BASE
from train import ROOT, FEATURES, metrics, sha256

START = pd.Timestamp('2021-03-01T00:00:00Z')
END = pd.Timestamp('2021-05-01T00:00:00Z')
EXPECTED_MODEL = '00cfb83d2c39e662f4396b64f2adb9ef30d8df6769fcd96490eb76ce0108b45d'
SNAPSHOT = ROOT / 'data' / 'smard-2021-mar-apr.csv'
REPORT = ROOT / 'static' / 'later-evaluation.json'


def get_json(url):
    """Use curl's configured networking; it is available in the documented environment."""
    result = subprocess.run(['curl', '--fail', '--silent', '--show-error', '--max-time', '30', url],
                            check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def score(snapshot=SNAPSHOT):
    artifact = ROOT / 'artifacts' / 'model.joblib'
    if sha256(artifact) != EXPECTED_MODEL:
        raise ValueError('Frozen model hash does not match protocol')
    bundle = joblib.load(artifact)
    frame = pd.read_csv(snapshot, parse_dates=['utc_timestamp']).set_index('utc_timestamp').asfreq('h')
    for lag in (24, 48, 168):
        frame[f'lag{lag}'] = frame['load'].shift(lag)
    frame['hour'], frame['weekday'], frame['month'] = frame.index.hour, frame.index.day_of_week, frame.index.month
    target = frame[(frame.index >= START) & (frame.index < END)]
    eligible = target.dropna(subset=['load', 'lag24', 'lag48', 'lag168'])
    if not len(eligible):
        raise ValueError('No complete target hours')
    model = bundle['model'].predict(eligible[FEATURES])
    low = bundle['quantile_models']['low'].predict(eligible[FEATURES])
    high = bundle['quantile_models']['high'].predict(eligible[FEATURES])
    expand = bundle['manifest']['calibration']['quantile']['validation_expansion_mw']
    lo, hi = np.minimum(low, high)-expand, np.maximum(low, high)+expand
    return {'target_start': START.isoformat(), 'target_end_exclusive': END.isoformat(),
            'expected_hours': int((END-START).total_seconds()/3600), 'evaluated_hours': len(eligible),
            'excluded_hours': int((END-START).total_seconds()/3600)-len(eligible),
            'model': metrics(eligible['load'],model), 'weekly_baseline': metrics(eligible['load'],eligible['lag168']),
            'daily_baseline': metrics(eligible['load'],eligible['lag24']),
            'quantile_coverage': round(float(((eligible['load']>=lo)&(eligible['load']<=hi)).mean()),4),
            'mean_interval_width_mw': round(float((hi-lo).mean()),2)}


def publish(frame, snapshot_dir, report_path):
    """Validate before publishing; preserve existing snapshots on failure or revision."""
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='currentcast-evaluation-', dir=snapshot_dir) as work:
        candidate = Path(work) / 'snapshot.csv'
        frame.to_csv(candidate, index_label='utc_timestamp')
        result = score(candidate)
        digest = sha256(candidate)
        snapshot = snapshot_dir / f'smard-2021-mar-apr-{digest}.csv'
        if snapshot.exists():
            if sha256(snapshot) != digest:
                raise ValueError('Existing content-addressed snapshot has an unexpected hash')
        else:
            os.replace(candidate, snapshot)
        result.update({'model_sha256': EXPECTED_MODEL, 'snapshot_sha256': digest,
            'snapshot_file': snapshot.relative_to(ROOT).as_posix() if snapshot.is_relative_to(ROOT) else str(snapshot),
            'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
            'source': 'Bundesnetzagentur SMARD, DE total grid load, series 410, CC BY 4.0',
            'limitations': 'Exploratory cross-source later evaluation; no independently timestamped preregistration, verified real-time availability, or incident labels.'})
        # Stage the report beside its destination so replacement is atomic on the same filesystem.
        report_temp = None
        try:
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=report_path.parent,
                                             prefix='.currentcast-report-', delete=False) as output:
                report_temp = Path(output.name)
                json.dump(result, output, indent=2)
                output.flush()
                os.fsync(output.fileno())
            os.replace(report_temp, report_path)
        finally:
            if report_temp is not None:
                report_temp.unlink(missing_ok=True)
        return result


def main():
    if sha256(ROOT / 'artifacts' / 'model.joblib') != EXPECTED_MODEL:
        raise ValueError('Frozen model hash does not match protocol')
    index = get_json(BASE+'index_hour.json')['timestamps']
    begin = START-pd.Timedelta(days=14)
    weeks = [n for n in index if begin <= pd.Timestamp(n,unit='ms',tz='UTC') < END]
    with ThreadPoolExecutor(max_workers=4) as pool:
        blocks = list(pool.map(lambda n:get_json(BASE+f'410_DE_hour_{n}.json')['series'],weeks))
    frame = pd.DataFrame([x for block in blocks for x in block],columns=['ms','load'])
    frame['utc_timestamp'] = pd.to_datetime(frame.pop('ms'),unit='ms',utc=True)
    frame['load'] = pd.to_numeric(frame['load'],errors='coerce')
    frame = frame.drop_duplicates('utc_timestamp').sort_values('utc_timestamp').set_index('utc_timestamp')
    frame = frame.loc[(frame.index >= START-pd.Timedelta(days=7)) & (frame.index < END)].asfreq('h')
    result = publish(frame, SNAPSHOT.parent, REPORT)
    print(json.dumps(result,indent=2))

if __name__ == '__main__':
    main()
