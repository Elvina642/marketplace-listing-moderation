# -*- coding: utf-8 -*-
"""Скачать фото локально по image_url из манифеста (в git файлов нет).

Пример:
  python scripts/fetch_photos_local.py data/etalon_violations_500/photo_violations_manifest.json
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "etalon_violations_500" / "photos_local"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path, help="JSON list with image_url + id fields")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, default=0, help="0 = all")
    args = ap.parse_args()

    rows = json.loads(args.manifest.read_text(encoding="utf-8"))
    if isinstance(rows, dict) and "items" in rows:
        rows = rows["items"]
    args.out.mkdir(parents=True, exist_ok=True)

    n_ok = n_skip = n_fail = 0
    for i, row in enumerate(rows):
        if args.limit and i >= args.limit:
            break
        url = (row.get("image_url") or "").strip()
        if not url:
            n_skip += 1
            continue
        item_id = row.get("item_id") or row.get("asin") or f"row_{i:04d}"
        ext = Path(url.split("?")[0]).suffix.lower() or ".jpg"
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            ext = ".jpg"
        dest = args.out / f"{item_id}{ext}"
        if dest.exists() and dest.stat().st_size > 0:
            n_skip += 1
            continue
        try:
            urllib.request.urlretrieve(url, dest)
            n_ok += 1
            print("ok", dest.name)
        except Exception as e:
            n_fail += 1
            print("fail", item_id, e)

    print(json.dumps({"downloaded": n_ok, "skipped": n_skip, "failed": n_fail, "out": str(args.out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
