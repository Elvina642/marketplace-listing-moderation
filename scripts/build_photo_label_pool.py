"""Собрать пул PHOTO-100 в формате pilot_100 для dual-label (без вызова API)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
OUT = ETALON / "label_photo_100"


def modality_of(channel: str) -> str:
    ch = (channel or "").strip().lower()
    parts = {p.strip() for p in ch.replace("|", ",").split(",") if p.strip()}
    has_img = bool(parts & {"image", "photo", "img"})
    has_txt = bool(parts & {"title", "description", "text", "price"})
    if has_img and has_txt:
        return "both"
    if has_img:
        return "photo"
    if has_txt:
        return "text"
    return "photo"


def main() -> None:
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    docs = []
    empty = []
    for it in items:
        rel = (it.get("image_url") or "").replace("\\", "/").strip()
        img_path = ""
        if rel:
            local = ETALON / rel
            if local.exists():
                img_path = f"data/etalon_violations_500/{rel}"
            else:
                empty.append({"slot": it["slot"], "item_id": it["item_id"], "reason": "missing_file", "rel": rel})
                continue
        else:
            empty.append({"slot": it["slot"], "item_id": it["item_id"], "reason": "no_image_url"})
            continue

        channel = it.get("channel") or ""
        docs.append(
            {
                "item_id": f"photo_{it['slot']:03d}_{it['item_id']}",
                "slot": it["slot"],
                "etalon_item_id": it["item_id"],
                "y_true": 1,
                "label_status": "violation",
                "difficulty": it.get("difficulty") or "",
                "modality": modality_of(channel),
                "title": it.get("title") or "",
                "description": it.get("description") or "",
                "price": it.get("price") or "",
                "city": it.get("city") or "",
                "rule_point": it.get("rule_point") or "",
                "rule_title": it.get("rule_title") or "",
                "group": it.get("group") or "",
                "channel": channel,
                "obfuscation": it.get("obfuscation") or "none",
                "evidence": it.get("evidence") or "",
                "image_path": img_path,
                "cover_kind": it.get("cover_kind") or "",
                "photo_source": it.get("photo_source") or "",
                "source": "photo_listings_100",
            }
        )

    OUT.mkdir(parents=True, exist_ok=True)
    docs = sorted(docs, key=lambda d: d["slot"])
    (OUT / "photo_100.json").write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(docs).to_csv(OUT / "photo_100.csv", index=False, encoding="utf-8-sig")

    meta = {
        "n": len(docs),
        "target_n": 100,
        "empty_or_missing": empty,
        "by_difficulty": dict(Counter(d["difficulty"] for d in docs)),
        "by_modality": dict(Counter(d["modality"] for d in docs)),
        "by_rule_point": dict(sorted(Counter(d["rule_point"] for d in docs).items())),
        "by_group": dict(Counter(d["group"] for d in docs)),
        "by_obfuscation": dict(Counter(d["obfuscation"] for d in docs)),
        "manifest": "data/etalon_violations_500/photo_listings_100_manifest.json",
        "spec": "docs/label_spec_v1.md",
        "models_suggested": {
            "A": "google/gemini-2.5-flash-lite",
            "B": "qwen/qwen3-vl-30b-a3b-instruct",
        },
        "note": "Пул для dual-label: title/description/price + image_path. Gold-поля не в промпт.",
    }
    (OUT / "photo_100_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print("wrote", OUT / "photo_100.json", "n=", len(docs))
    print("wrote", OUT / "photo_100.csv")
    print("wrote", OUT / "photo_100_meta.json")
    print("by_difficulty", meta["by_difficulty"])
    print("by_modality", meta["by_modality"])
    if empty:
        print("skipped", len(empty), [e["slot"] for e in empty])


if __name__ == "__main__":
    main()
