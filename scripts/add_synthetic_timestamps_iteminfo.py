# -*- coding: utf-8 -*-
"""Синтетические event/ingest/label_ready для ItemInfo (~1.3M+).

Те же допущения, что у эталона 500:
- ingest: медиана ~20 мин, max 12 ч
- label_ready: медиана 24 ч, max 7 суток
Зерно 42. Время детерминировано от itemID → train/val/test согласованы.

Запуск из ноутбука или CLI:
  python scripts/add_synthetic_timestamps_iteminfo.py
  python scripts/add_synthetic_timestamps_iteminfo.py --parts test
  python scripts/add_synthetic_timestamps_iteminfo.py --parts train,test,split
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "dataset"
SEED = 42
PERIOD_START = np.datetime64("2025-01-01T00:00:00")
PERIOD_DAYS = 90
CHUNK = 100_000


def _u01(item_id: str, salt: str) -> float:
    h = hashlib.sha256(f"{SEED}:{salt}:{item_id}".encode("utf-8")).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def _lognormal_from_u(u: float, median: float, sigma: float, lo: float, hi: float) -> float:
    # u ~ Uniform(0,1) → approx lognormal via inverse through normal quantile
    # clip u away from 0/1 for erfinv stability
    u = min(max(u, 1e-12), 1 - 1e-12)
    # Φ^{-1}(u) ≈ √2 erfinv(2u-1)
    from math import erfinv, exp, log, sqrt

    z = sqrt(2.0) * erfinv(2.0 * u - 1.0)
    raw = exp(log(median) + sigma * z)
    return float(min(max(raw, lo), hi))


def times_for_id(item_id: str) -> dict[str, object]:
    day = _u01(item_id, "day") * PERIOD_DAYS
    tod_h = _u01(item_id, "tod") * 24.0
    minute = int(_u01(item_id, "min") * 60) % 60
    event = PERIOD_START + np.timedelta64(int(day * 24 * 60 + tod_h * 60), "m")
    event = event + np.timedelta64(minute, "m")

    ingest_delay_h = _lognormal_from_u(_u01(item_id, "ingest"), 20 / 60, 0.9, 1 / 60, 12.0)
    label_delay_h = _lognormal_from_u(_u01(item_id, "label"), 24.0, 0.75, 1.0, 7 * 24.0)

    ingest = event + np.timedelta64(int(round(ingest_delay_h * 60)), "m")
    label_ready = ingest + np.timedelta64(int(round(label_delay_h * 60)), "m")

    def fmt(ts: np.datetime64) -> str:
        return pd.Timestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "event_time": fmt(event),
        "ingest_time": fmt(ingest),
        "label_ready_time": fmt(label_ready),
        "label_delay_hours": round(label_delay_h, 3),
        "ingest_delay_minutes": round(ingest_delay_h * 60, 3),
    }


TIME_COLS = [
    "event_time",
    "ingest_time",
    "label_ready_time",
    "label_delay_hours",
    "ingest_delay_minutes",
]


def stamp_csv(path: Path, inplace: bool = True) -> dict:
    if not path.exists():
        raise FileNotFoundError(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    n = 0
    delay_h: list[float] = []
    first_event = None
    last_event = None

    reader = pd.read_csv(path, chunksize=CHUNK, dtype=str, keep_default_na=False)
    wrote_header = False
    for chunk in reader:
        # drop old time cols if re-run
        keep = [c for c in chunk.columns if c not in TIME_COLS]
        chunk = chunk[keep]
        rows = [times_for_id(str(i)) for i in chunk["itemID"].tolist()]
        times = pd.DataFrame(rows)
        out = pd.concat([chunk.reset_index(drop=True), times], axis=1)
        out.to_csv(tmp, mode="a", index=False, header=not wrote_header, encoding="utf-8")
        wrote_header = True
        n += len(out)
        delay_h.extend(times["label_delay_hours"].astype(float).tolist())
        ev = times["event_time"].tolist()
        first_event = ev[0] if first_event is None else first_event
        last_event = ev[-1]
        print(f"  {path.name}: {n:,}", flush=True)

    if inplace:
        shutil.move(str(tmp), str(path))
        out_path = path
    else:
        out_path = path.with_name(path.stem + "_timed.csv")
        shutil.move(str(tmp), str(out_path))

    arr = np.asarray(delay_h, dtype=float)
    return {
        "file": str(out_path),
        "n": n,
        "label_delay_hours_median": float(np.median(arr)) if n else None,
        "label_delay_hours_p95": float(np.quantile(arr, 0.95)) if n else None,
        "event_first_seen": first_event,
        "event_last_seen": last_event,
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--parts",
        default="test",
        help="через запятую: test | train | train_fit | val | split | all",
    )
    args = p.parse_args(argv)
    tokens = {t.strip().lower() for t in args.parts.split(",") if t.strip()}
    if "all" in tokens:
        tokens = {"train", "test", "train_fit", "val"}
    if "split" in tokens:
        tokens |= {"train_fit", "val", "test"}
        tokens.discard("split")

    mapping = {
        "train": OUT / "listings_train.csv",
        "test": OUT / "listings_test.csv",
        "train_fit": OUT / "split" / "train_fit.csv",
        "val": OUT / "split" / "val.csv",
        "test_split": OUT / "split" / "test.csv",
    }
    # test → и listings_test, и split/test (одна схема itemID)
    paths: list[Path] = []
    if "train" in tokens:
        paths.append(mapping["train"])
    if "test" in tokens:
        paths.append(mapping["test"])
        paths.append(OUT / "split" / "test.csv")
    if "train_fit" in tokens:
        paths.append(mapping["train_fit"])
    if "val" in tokens:
        paths.append(mapping["val"])

    # unique preserve order
    seen: set[Path] = set()
    uniq: list[Path] = []
    for path in paths:
        if path not in seen:
            seen.add(path)
            uniq.append(path)

    results = []
    for path in uniq:
        print("stamp", path)
        results.append(stamp_csv(path))

    meta = {
        "seed": SEED,
        "period_start_utc": str(PERIOD_START),
        "period_days": PERIOD_DAYS,
        "assumptions": {
            "ingest_delay_median_minutes": 20,
            "ingest_delay_max_hours": 12,
            "label_delay_median_hours": 24,
            "label_delay_max_days": 7,
            "feature_window_hours": 0,
            "split_gap_days_min": 7,
            "note": "синтетика на ItemInfo; детерминировано от itemID; не лог Авито",
        },
        "files": results,
    }
    meta_path = OUT / "timestamps_iteminfo_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", meta_path)
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
