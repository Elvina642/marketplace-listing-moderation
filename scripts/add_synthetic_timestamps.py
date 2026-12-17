# -*- coding: utf-8 -*-
"""Синтетические даты для эталона: публикация, поступление, созревание метки.

Допущения (design):
- задержка метки: медиана 24 ч, предел 7 суток
- поступление после публикации: медиана ~20 мин, не больше 12 ч
Зерно 42. Времена в UTC, ISO-8601.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
POOL = ETALON / "label_photo_100"
SEED = 42
PERIOD_START = np.datetime64("2025-01-01T00:00:00")
PERIOD_DAYS = 90  # дрейф потока за квартал


def _lognormal_hours(rng: np.random.Generator, n: int, median_h: float, sigma: float, lo: float, hi: float) -> np.ndarray:
    raw = rng.lognormal(mean=np.log(median_h), sigma=sigma, size=n)
    return np.clip(raw, lo, hi)


def main() -> None:
    rng = np.random.default_rng(SEED)
    path = ETALON / "violations_500.csv"
    df = pd.read_csv(path)
    n = len(df)

    # стабильный порядок по item_id → равномерный дрейф во времени + шум
    order = np.argsort(df["item_id"].astype(str).to_numpy())
    ranks = np.empty(n, dtype=float)
    ranks[order] = np.linspace(0.0, 1.0, n)
    day = ranks * PERIOD_DAYS + rng.normal(0.0, 0.4, size=n)
    day = np.clip(day, 0.0, PERIOD_DAYS - 1e-6)
    # время внутри суток
    tod_h = rng.uniform(0.0, 24.0, size=n)
    event = PERIOD_START + (day * 24 + tod_h).astype("timedelta64[h]")
    # минутная сетка
    event = event.astype("datetime64[m]") + rng.integers(0, 60, size=n).astype("timedelta64[m]")

    ingest_delay_h = _lognormal_hours(rng, n, median_h=20 / 60, sigma=0.9, lo=1 / 60, hi=12.0)
    label_delay_h = _lognormal_hours(rng, n, median_h=24.0, sigma=0.75, lo=1.0, hi=7 * 24.0)

    ingest = event + (ingest_delay_h * 60).astype("timedelta64[m]")
    label_ready = ingest + (label_delay_h * 60).astype("timedelta64[m]")

    df["event_time"] = pd.to_datetime(pd.Series(event)).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df["ingest_time"] = pd.to_datetime(pd.Series(ingest)).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df["label_ready_time"] = pd.to_datetime(pd.Series(label_ready)).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df["label_delay_hours"] = np.round(label_delay_h, 3)
    df["ingest_delay_minutes"] = np.round(ingest_delay_h * 60, 3)

    df.to_csv(path, index=False, encoding="utf-8-sig")

    meta = {
        "seed": SEED,
        "period_start_utc": str(PERIOD_START),
        "period_days": PERIOD_DAYS,
        "fields": {
            "event_time": "дата публикации объявления",
            "ingest_time": "дата поступления в систему модерации",
            "label_ready_time": "когда метка считается созревшей",
        },
        "assumptions": {
            "ingest_delay_median_minutes": 20,
            "ingest_delay_max_hours": 12,
            "label_delay_median_hours": 24,
            "label_delay_max_days": 7,
            "feature_window_hours": 0,
            "split_gap_days_min": 7,
            "note": "синтетика; параметры как допущение design, не лог Авито",
        },
        "realized": {
            "n": n,
            "ingest_delay_minutes_median": float(np.median(ingest_delay_h * 60)),
            "label_delay_hours_median": float(np.median(label_delay_h)),
            "label_delay_hours_p95": float(np.quantile(label_delay_h, 0.95)),
            "event_min": df["event_time"].min(),
            "event_max": df["event_time"].max(),
        },
    }
    meta_path = ETALON / "timestamps_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # PHOTO-100 и gold
    by_et = df.set_index("item_id")
    photo_json = POOL / "photo_100.json"
    if photo_json.exists():
        docs = json.loads(photo_json.read_text(encoding="utf-8"))
        for d in docs:
            et = d.get("etalon_item_id") or ""
            if et in by_et.index:
                row = by_et.loc[et]
                d["event_time"] = row["event_time"]
                d["ingest_time"] = row["ingest_time"]
                d["label_ready_time"] = row["label_ready_time"]
                d["label_delay_hours"] = float(row["label_delay_hours"])
        photo_json.write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")
        pd.DataFrame(docs).to_csv(POOL / "photo_100.csv", index=False, encoding="utf-8-sig")

    gold_path = POOL / "gold_photo_v2.json"
    if gold_path.exists():
        gold = json.loads(gold_path.read_text(encoding="utf-8"))
        for it in gold.get("items", []):
            et = it.get("etalon_item_id") or ""
            if et in by_et.index:
                row = by_et.loc[et]
                it["event_time"] = row["event_time"]
                it["ingest_time"] = row["ingest_time"]
                it["label_ready_time"] = row["label_ready_time"]
                it["label_delay_hours"] = float(row["label_delay_hours"])
        gold["timestamps"] = meta["assumptions"]
        gold_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
        pd.DataFrame(gold["items"]).to_csv(POOL / "gold_photo_v2.csv", index=False, encoding="utf-8-sig")

    print("wrote", path)
    print("wrote", meta_path)
    print("realized", meta["realized"])


if __name__ == "__main__":
    main()
