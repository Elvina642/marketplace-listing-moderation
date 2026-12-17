"""Normalize Label Studio PHOTO export → photo_labels.json (label_instruction fields)."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXPORT = ROOT / "data/etalon_violations_500/label_studio/exports/photo_ls_export.json"
DEFAULT_OUT = ROOT / "data/etalon_violations_500/photo_labels.json"


def _from_results(results: list) -> dict:
    out: dict = {
        "label_status": None,
        "difficulty": None,
        "rule_point": None,
        "rule_point_other": None,
        "channel": "image",
        "obfuscation": [],
        "evidence": None,
        "comment": None,
    }
    for r in results:
        fr = r.get("from_name")
        val = r.get("value") or {}
        if fr == "label_status" and val.get("choices"):
            out["label_status"] = val["choices"][0]
        elif fr == "difficulty" and val.get("choices"):
            out["difficulty"] = val["choices"][0]
        elif fr == "rule_point" and val.get("choices"):
            out["rule_point"] = val["choices"][0]
        elif fr == "channel" and val.get("choices"):
            out["channel"] = val["choices"][0]
        elif fr == "obfuscation" and val.get("choices"):
            out["obfuscation"] = list(val["choices"])
        elif fr == "evidence" and val.get("text"):
            out["evidence"] = val["text"][0].strip()
        elif fr == "rule_point_other" and val.get("text"):
            out["rule_point_other"] = val["text"][0].strip()
        elif fr == "comment" and val.get("text"):
            out["comment"] = val["text"][0].strip()
    if out["rule_point"] == "other" and out["rule_point_other"]:
        out["rule_point"] = out["rule_point_other"]
    if isinstance(out["obfuscation"], list):
        out["obfuscation"] = "|".join(out["obfuscation"]) if out["obfuscation"] else "PHOTO"
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", type=Path, default=DEFAULT_EXPORT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    if not args.export.exists():
        raise SystemExit(
            f"нет экспорта: {args.export}\n"
            "Export JSON из Label Studio → этот путь (или --export)"
        )

    raw = json.loads(args.export.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "tasks" in raw:
        raw = raw["tasks"]

    rows = []
    for task in raw:
        data = task.get("data") or {}
        anns = task.get("annotations") or []
        if not anns:
            continue
        # last completed annotation
        ann = anns[-1]
        fields = _from_results(ann.get("result") or [])
        rows.append(
            {
                "item_id": data.get("item_id") or (task.get("meta") or {}).get("item_id"),
                "asin": data.get("asin"),
                "image_file": data.get("image_file"),
                **fields,
                "label_source": "human",
                "policy_version": "v1",
                "labeled_date": date.today().isoformat(),
            }
        )

    by_diff = Counter(r["difficulty"] for r in rows)
    by_status = Counter(r["label_status"] for r in rows)
    payload = {
        "n": len(rows),
        "by_difficulty": dict(by_diff),
        "by_status": dict(by_status),
        "split_target": {"surface": 30, "hard": 70},
        "items": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {args.out} n={len(rows)}")
    print("difficulty:", dict(by_diff), "target surface=30 hard=70")
    print("status:", dict(by_status))
    if by_diff.get("surface", 0) > 30 or by_diff.get("hard", 0) > 70:
        print("WARN: counts outside 30/70 target")


if __name__ == "__main__":
    main()
