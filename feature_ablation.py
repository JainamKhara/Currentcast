"""Exploratory validation-only feature ablations for the fixed forecasting setup."""
import json
import os
import platform
import tempfile
from pathlib import Path
import pandas as pd
import sklearn
from train import DATA, EXPECTED_SOURCE_SHA256, FEATURES, ROOT, WINDOWS, make_model, metrics, prepare, sha256

OUTPUT = ROOT / 'static' / 'feature-ablation.json'
VARIANTS = {
    'all_features': FEATURES,
    'without_48h_lag': [f for f in FEATURES if f != 'lag48'],
    'lags_only': ['lag24', 'lag48', 'lag168'],
    'calendar_only': ['hour', 'weekday', 'month'],
}


def validation_splits(df, starts=WINDOWS):
    for label in starts:
        start = pd.Timestamp(label, tz='UTC')
        val_start = start - pd.Timedelta(days=60)
        train = df[df.index < val_start]
        validation = df[(df.index >= val_start) & (df.index < start)]
        if min(len(train), len(validation)) < 500:
            raise ValueError('Insufficient validation window: '+label)
        yield label, train, validation


def run(output=OUTPUT):
    source_hash = sha256(DATA)
    if source_hash != EXPECTED_SOURCE_SHA256:
        raise ValueError('Source does not match the documented SMARD snapshot.')
    frame = prepare()
    windows = []
    for label, train, validation in validation_splits(frame):
        results = {}
        for name, columns in VARIANTS.items():
            model = make_model()
            model.fit(train[columns], train['load'])
            results[name] = metrics(validation['load'], model.predict(validation[columns]))
            print(label, name, results[name], flush=True)
        windows.append({'test_window_start':label,'train_end':train.index.max().isoformat(),
                        'validation_start':validation.index.min().isoformat(),
                        'validation_end':validation.index.max().isoformat(),
                        'validation_hours':len(validation), 'models':results,
                        'weekly_baseline':metrics(validation['load'],validation['lag168'])})
    report = {'title':'Exploratory validation-only feature ablation','source_sha256':source_hash,
              'python':platform.python_version(),'scikit_learn':sklearn.__version__,
              'seed':42,'features':VARIANTS,'windows':windows,
              'limitations':'These previously inspected windows and feature variants are exploratory. '
              'No test window was used in these fits or scores. '
              'Point-in-time availability and data revisions remain unverified. '
              'No weather or holiday data is included.'}
    output.parent.mkdir(exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=output.parent,delete=False,prefix='.ablation-') as stream:
            name=Path(stream.name)
            json.dump(report,stream,indent=2,allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,output)
    finally:
        if name is not None:name.unlink(missing_ok=True)
    return report


if __name__ == '__main__':
    run()
