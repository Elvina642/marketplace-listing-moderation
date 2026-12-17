# -*- coding: utf-8 -*-
"""JSON import for Label Studio: one data key `image` (local file paths)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LS = ROOT / "data" / "etalon_violations_500" / "label_studio"
PHOTOS = LS / "arbiter_39_photos"
MANIFEST = LS / "arbiter_39_manifest.csv"
OUT = LS / "arbiter_39_import.json"


def main() -> None:
    man = pd.read_csv(MANIFEST)
    tasks = []
    for r in man.itertuples(index=False):
        img = PHOTOS / r.file
        if not img.exists():
            raise SystemExit(f"missing {img}")
        tasks.append(
            {
                "data": {
                    "image": img.resolve().as_uri(),
                },
                "meta": {
                    "n": int(r.n),
                    "item_id": r.item_id,
                    "file": r.file,
                    "title": r.title,
                    "description": r.description,
                    "A_status": r.A_status,
                    "B_status": r.B_status,
                    "A_rule": str(r.A_rule),
                    "B_rule": str(r.B_rule),
                    "gold_rule_hint": str(r.gold_rule_hint),
                },
            }
        )
    OUT.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "tasks", len(tasks))


if __name__ == "__main__":
    main()
