"""Download the shareable SMARD hourly German total-load series for this demo."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import subprocess
import pandas as pd

BASE = "https://www.smard.de/app/chart_data/410/DE/"
START = pd.Timestamp("2018-01-01", tz="UTC")
END = pd.Timestamp("2020-10-01", tz="UTC")


def get(url):
    result = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--retry", "2", "--max-time", "40", url],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def main():
    weeks = [value for value in get(BASE + "index_hour.json")["timestamps"]
             if START - pd.Timedelta(days=7) <= pd.Timestamp(value, unit="ms", tz="UTC") < END]
    print(f"Downloading {len(weeks)} weekly SMARD files", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        blocks = list(pool.map(lambda n: get(BASE + f"410_DE_hour_{n}.json")["series"], weeks))
    frame = pd.DataFrame([row for block in blocks for row in block], columns=["timestamp", "load"])
    frame["utc_timestamp"] = pd.to_datetime(frame.pop("timestamp"), unit="ms", utc=True)
    frame = frame[(frame.utc_timestamp >= START) & (frame.utc_timestamp < END)]
    frame = frame.drop_duplicates("utc_timestamp").sort_values("utc_timestamp")
    if len(frame) < 20000 or frame["load"].isna().any():
        raise ValueError("SMARD download was incomplete; no snapshot written")
    frame = frame.rename(columns={"load": "DE_load_actual_entsoe_transparency"})
    dest = Path(__file__).resolve().parent / "data" / "smard-load.csv"
    dest.parent.mkdir(exist_ok=True)
    frame[["utc_timestamp", "DE_load_actual_entsoe_transparency"]].to_csv(dest, index=False)
    print(f"Wrote {len(frame)} hourly observations to {dest}")


if __name__ == "__main__":
    main()
