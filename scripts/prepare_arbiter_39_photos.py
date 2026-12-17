"""Скопировать 39 фото из disagree_photo_v2 в папку для Label Studio."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
POOL = ETALON / "label_photo_100"
OUT = ETALON / "label_studio" / "arbiter_39_photos"
MANIFEST = ETALON / "label_studio" / "arbiter_39_manifest.csv"


def main() -> None:
    docs = {d["item_id"]: d for d in json.loads((POOL / "photo_100.json").read_text(encoding="utf-8"))}
    df = pd.read_csv(POOL / "disagree_photo_v2.csv")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)

    rows = []
    missing = []
    for i, r in enumerate(df.itertuples(index=False), start=1):
        item_id = r.item_id
        d = docs.get(item_id)
        if not d:
            missing.append(item_id)
            continue
        src = ROOT / d["image_path"]
        if not src.exists():
            missing.append(item_id)
            continue
        # порядковый префикс удобен в LS
        fname = f"{i:02d}_{item_id}{src.suffix.lower()}"
        dst = OUT / fname
        shutil.copy2(src, dst)
        rows.append(
            {
                "n": i,
                "file": fname,
                "item_id": item_id,
                "title": d.get("title", ""),
                "description": d.get("description", ""),
                "price": d.get("price", ""),
                "difficulty": d.get("difficulty", ""),
                "A_status": getattr(r, "A_status", ""),
                "B_status": getattr(r, "B_status", ""),
                "A_rule": getattr(r, "A_rule", ""),
                "B_rule": getattr(r, "B_rule", ""),
                "gold_rule_hint": d.get("rule_point", ""),
            }
        )

    man = pd.DataFrame(rows)
    man.to_csv(MANIFEST, index=False, encoding="utf-8-sig")
    print("photos", len(rows), "->", OUT)
    print("manifest", MANIFEST)
    if missing:
        print("missing", missing)


if __name__ == "__main__":
    main()
