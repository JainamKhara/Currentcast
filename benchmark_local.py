"""Small, read-only benchmark for a local Currentcast service, not a production load test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import ipaddress
import json
import platform
import statistics
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PAYLOAD = json.dumps({'target_time':'2020-09-30T23:00:00Z','lag24':45000,
                      'lag48':47000,'lag168':46000,'change_percent':0}).encode()


def local_origin(value):
    parsed = urlsplit(value)
    try:
        host = parsed.hostname or ''
        loopback = host.lower() == 'localhost' or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback or parsed.scheme not in ('http', 'https') or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        raise ValueError('Benchmark accepts only a loopback origin without a path or credentials.')
    return value.rstrip('/')


def call(origin, route, data=None):
    request = Request(origin+route, data=data, headers={'Content-Type':'application/json'} if data else {})
    start = perf_counter()
    with urlopen(request, timeout=30) as response:
        body = response.read()
        if response.status != 200:
            raise RuntimeError('Unexpected HTTP status '+str(response.status))
    return {'milliseconds':round((perf_counter()-start)*1000,2),'response_bytes':len(body)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='http://127.0.0.1:3001')
    parser.add_argument('--rounds', type=int, default=8, choices=range(2,31), metavar='2..30')
    args = parser.parse_args()
    origin = local_origin(args.base)
    # One warm-up avoids presenting model deserialization as steady-state latency.
    cold = call(origin, '/api/scenario', PAYLOAD)
    serial = [call(origin, '/api/backtest') for _ in range(args.rounds)]
    with ThreadPoolExecutor(max_workers=4) as workers:
        concurrent = list(workers.map(lambda _:call(origin, '/api/scenario', PAYLOAD), range(args.rounds)))
    report = {'scope':'Local smoke measurement, not a production or capacity benchmark',
              'utc':datetime.now(timezone.utc).isoformat(),'platform':platform.platform(),
              'origin':origin,'scenario_first_request':cold,
              'backtest_response_bytes':serial[0]['response_bytes'],
              'backtest_serial_median_ms':round(statistics.median(x['milliseconds'] for x in serial),2),
              'scenario_concurrency':4,'scenario_requests':len(concurrent),
              'scenario_concurrent_median_ms':round(statistics.median(x['milliseconds'] for x in concurrent),2),
              'scenario_concurrent_max_ms':round(max(x['milliseconds'] for x in concurrent),2)}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
