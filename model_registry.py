"""Content-addressed local registry for trusted model artifacts; never activates a model."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent
DEFAULT_REGISTRY = ROOT / 'artifacts' / 'registry'


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def verify(entry, *, enforce_name=True):
    entry = Path(entry)
    metadata = json.loads((entry / 'metadata.json').read_text(encoding='utf-8'))
    expected_name = metadata['model_sha256'] + '-' + metadata['manifest_sha256']
    if enforce_name and entry.name != expected_name:
        raise ValueError('Registry entry name does not match the recorded hashes.')
    if digest(entry / 'model.joblib') != metadata['model_sha256']:
        raise ValueError('Registered model hash mismatch.')
    if digest(entry / 'manifest.json') != metadata['manifest_sha256']:
        raise ValueError('Registered manifest hash mismatch.')
    manifest = json.loads((entry / 'manifest.json').read_text(encoding='utf-8'))
    if not all(key in manifest for key in ('model','source_sha256','training_cutoff','features')):
        raise ValueError('Registered manifest is missing required provenance.')
    return metadata


def register(model, manifest, registry=DEFAULT_REGISTRY):
    model, manifest, registry = Path(model), Path(manifest), Path(registry)
    info = json.loads(manifest.read_text(encoding='utf-8'))
    if not all(key in info for key in ('model','source_sha256','training_cutoff','features')):
        raise ValueError('Manifest is missing required provenance.')
    model_sha, manifest_sha = digest(model), digest(manifest)
    registry.mkdir(parents=True, exist_ok=True)
    registry = registry.resolve()
    destination = registry / (model_sha+'-'+manifest_sha)
    if destination.exists():
        existing = verify(destination)
        if existing['model_sha256'] != model_sha or existing['manifest_sha256'] != manifest_sha:
            raise ValueError('Existing registry entry does not match its name.')
        return destination
    # Staging directory is always created inside the resolved registry root.
    with tempfile.TemporaryDirectory(prefix='.staging-', dir=registry) as directory:
        work = Path(directory)
        if work.resolve().parent != registry:
            raise ValueError('Registry staging directory is outside its root.')
        shutil.copyfile(model, work / 'model.joblib')
        shutil.copyfile(manifest, work / 'manifest.json')
        record = {'model_sha256':model_sha,'manifest_sha256':manifest_sha,
                  'registered_at_utc':datetime.now(timezone.utc).isoformat(),
                  'model':info['model'],'source_sha256':info['source_sha256'],
                  'training_cutoff':info['training_cutoff'],
                  'note':'Manifest supplied by operator; association with model is not independently validated. Local candidate snapshot; no activation or production monitoring.'}
        (work / 'metadata.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
        verify(work, enforce_name=False)
        try:
            os.rename(work, destination)
        except FileExistsError:
            verify(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    add = sub.add_parser('register', help='Copy a trusted model and manifest without changing the active model')
    add.add_argument('--model', type=Path, default=ROOT/'artifacts'/'model.joblib')
    add.add_argument('--manifest', type=Path, default=ROOT/'artifacts'/'manifest.json')
    add.add_argument('--registry', type=Path, default=DEFAULT_REGISTRY)
    check = sub.add_parser('verify', help='Verify an existing registry entry')
    check.add_argument('entry', type=Path)
    args = parser.parse_args()
    if args.command == 'register':
        print(register(args.model,args.manifest,args.registry))
    else:
        print(json.dumps(verify(args.entry),indent=2))


if __name__ == '__main__':
    main()
