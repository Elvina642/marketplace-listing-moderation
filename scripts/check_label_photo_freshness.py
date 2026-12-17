# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "etalon_violations_500"
POOL = ROOT / "label_photo_100"


def fmt_lab(x):
    if not x:
        return None
    if isinstance(x, dict):
        return (x.get("label_status") or x.get("status"), x.get("rule_point"))
    return x


def main() -> None:
    man = json.loads((ROOT / "photo_listings_100_manifest.json").read_text(encoding="utf-8"))
    user = {
        int(it["slot"]): it
        for it in man["items"]
        if str(it.get("photo_source", "")).startswith("user:")
    }
    pool = json.loads((POOL / "photo_100.json").read_text(encoding="utf-8"))
    pool_by_slot = {int(d["slot"]): d for d in pool}
    v2 = json.loads((POOL / "labels_photo_v2.json").read_text(encoding="utf-8"))
    mk = list(v2["labels"].keys())
    A, B = mk[0], mk[1]

    print("models", v2.get("models"))
    print("=== user-updated slots in photo_100 (v2 labels) ===")
    in_pool = 0
    for slot, it in sorted(user.items()):
        if slot not in pool_by_slot:
            continue
        in_pool += 1
        iid = pool_by_slot[slot]["item_id"]
        img = ROOT / (it.get("image_url") or "")
        h = hashlib.md5(img.read_bytes()).hexdigest()[:8] if img.exists() else "missing"
        la = v2["labels"][A].get(iid)
        lb = v2["labels"][B].get(iid)
        title = (it.get("title") or "")[:32]
        print(f"slot {slot:3} {iid:28} md5={h} A={fmt_lab(la)} B={fmt_lab(lb)} | {title}")
    print("user slots in pool", in_pool, "of", len(user))

    c1 = POOL / "llm_cache_label_photo_v1_2labels.jsonl"
    c2 = POOL / "llm_cache_label_photo_v2.jsonl"
    l1 = c1.read_text(encoding="utf-8").splitlines() if c1.exists() else []
    l2 = c2.read_text(encoding="utf-8").splitlines() if c2.exists() else []
    print("v1 cache lines", len(l1), "(full fresh ~188)")
    print("v2 cache lines", len(l2), "(grows across runs; key includes image bytes)")

    newest_user = max(
        (ROOT / it["image_url"]).stat().st_mtime
        for it in user.values()
        if it.get("image_url") and (ROOT / it["image_url"]).exists()
    )
    v1t = (POOL / "labels_photo_v1.json").stat().st_mtime
    v2t = (POOL / "labels_photo_v2.json").stat().st_mtime
    print("newest user photo", datetime.fromtimestamp(newest_user))
    print("labels v1", datetime.fromtimestamp(v1t), "after photos?", v1t > newest_user)
    print("labels v2", datetime.fromtimestamp(v2t), "after photos?", v2t > newest_user)

    # Spot-check: old wrong image for slot 28 was face/therapy; new should differ in size/hash
    for slot in (15, 28, 31, 70):
        it = user.get(slot) or next((x for x in man["items"] if int(x["slot"]) == slot), None)
        if not it:
            continue
        p = ROOT / (it.get("image_url") or "")
        print(
            "file",
            slot,
            p.name if p else None,
            "exists",
            p.exists(),
            "size",
            p.stat().st_size if p.exists() else None,
            "src",
            it.get("photo_source"),
        )


if __name__ == "__main__":
    main()
