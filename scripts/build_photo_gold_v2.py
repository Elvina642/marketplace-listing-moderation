# -*- coding: utf-8 -*-
"""Merge v2 dual-label consensus + human arbiter into PHOTO-100 gold."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
POOL = ROOT / "data" / "etalon_violations_500" / "label_photo_100"


def norm_status(v) -> str:
    s = str(v or "").strip().lower()
    return s if s in {"violation", "ok", "unknown", "dispute"} else "unknown"


def norm_rule(v) -> str:
    s = str(v or "").strip()
    if s.lower() in {"", "null", "none", "-", "nan"}:
        return ""
    m = re.search(r"\d+(?:\.\d+)?", s)
    return m.group(0) if m else s


def main() -> None:
    docs = json.loads((POOL / "photo_100.json").read_text(encoding="utf-8"))
    v2 = json.loads((POOL / "labels_photo_v2.json").read_text(encoding="utf-8"))
    arb = json.loads((POOL / "arbiter_gold_v2.json").read_text(encoding="utf-8"))
    disagree_ids = {
        r.item_id
        for r in pd.read_csv(POOL / "disagree_photo_v2.csv").itertuples(index=False)
    }
    arb_by_id = {it["item_id"]: it for it in arb["items"] if it.get("label_status")}

    a_all = v2["labels"]["A, v2"]
    b_all = v2["labels"]["B, v2"]

    rows = []
    for d in docs:
        doc_id = d["item_id"]
        av = a_all[doc_id]["values"]
        bv = b_all[doc_id]["values"]
        a_st, b_st = norm_status(av.get("label_status")), norm_status(bv.get("label_status"))
        a_rp, b_rp = norm_rule(av.get("rule_point")), norm_rule(bv.get("rule_point"))

        if doc_id in arb_by_id:
            g = arb_by_id[doc_id]
            st = norm_status(g.get("label_status"))
            rp = norm_rule(g.get("rule_point"))
            source = "arbiter"
        elif doc_id in disagree_ids:
            raise SystemExit(f"disagree without arbiter gold: {doc_id}")
        else:
            # full-field agreement in disagree export → take A (== B on compared fields)
            if a_st != b_st or a_rp != b_rp:
                # safety: status/rule mismatch should have been in disagree
                raise SystemExit(f"consensus mismatch status/rule: {doc_id} {a_st}/{a_rp} vs {b_st}/{b_rp}")
            st, rp = a_st, a_rp
            source = "consensus_ab"

        if st in {"ok", "unknown"}:
            rp = ""

        rows.append(
            {
                "item_id": doc_id,
                "slot": int(d.get("slot") or 0),
                "etalon_item_id": d.get("etalon_item_id") or "",
                "title": d.get("title") or "",
                "difficulty": d.get("difficulty") or "",
                "modality": d.get("modality") or "",
                "channel_plan": d.get("channel") or "",
                "etalon_rule_plan": d.get("rule_point") or "",
                "y_true_plan": d.get("y_true"),
                "A_status": a_st,
                "B_status": b_st,
                "A_rule": a_rp,
                "B_rule": b_rp,
                "label_status": st,
                "rule_point": rp,
                "source": source,
                "image_path": d.get("image_path") or "",
            }
        )

    out = {
        "n": len(rows),
        "spec": "v2",
        "pool": "label_photo_100",
        "models": v2.get("models"),
        "composition": dict(Counter(r["source"] for r in rows)),
        "by_status": dict(Counter(r["label_status"] for r in rows)),
        "by_rule_point": dict(sorted(Counter(r["rule_point"] for r in rows).items())),
        "items": rows,
    }

    json_path = POOL / "gold_photo_v2.json"
    csv_path = POOL / "gold_photo_v2.csv"
    json_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(rows).to_csv(csv_path, index=False, encoding="utf-8-sig")

    vs_plan = sum(
        1
        for r in rows
        if r["label_status"] == "violation"
        and r["rule_point"]
        and r["rule_point"] != norm_rule(r["etalon_rule_plan"])
    )
    print("wrote", json_path)
    print("wrote", csv_path)
    print("composition", out["composition"])
    print("by_status", out["by_status"])
    print("by_rule", out["by_rule_point"])
    print("violation rule != etalon plan", vs_plan)


if __name__ == "__main__":
    main()
