# -*- coding: utf-8 -*-
"""Превью пула hard из etalon: стратифицированная выборка по group."""
from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "etalon_violations_500" / "violations_500.csv"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    ap.add_argument("--per-group", type=int, default=2)
    ap.add_argument("--group", type=str, default="", help="только одна group, напр. medicine")
    ap.add_argument("--obf", type=str, default="", help="фильтр obfuscation содержит, напр. EUPH")
    ap.add_argument("--n", type=int, default=0, help="если >0 — случайные n hard вместо стратификации")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=None, help="опционально сохранить sample CSV")
    args = ap.parse_args()

    rows = [
        r
        for r in csv.DictReader(args.csv.open(encoding="utf-8"))
        if r.get("difficulty") == "hard"
    ]
    if args.group:
        rows = [r for r in rows if r.get("group") == args.group]
    if args.obf:
        rows = [r for r in rows if args.obf in (r.get("obfuscation") or "")]

    rng = random.Random(args.seed)
    if args.n > 0:
        sample = rows[:]
        rng.shuffle(sample)
        sample = sample[: args.n]
    else:
        by = defaultdict(list)
        for r in rows:
            by[r.get("group") or "?"].append(r)
        sample = []
        for g in sorted(by):
            pool = by[g][:]
            rng.shuffle(pool)
            sample.extend(pool[: args.per_group])

    print(f"HARD pool filtered={len(rows)} sample={len(sample)}")
    print()
    for i, r in enumerate(sample, 1):
        print("=" * 70)
        print(
            f"{i}. {r.get('item_id')} | {r.get('group')} | p.{r.get('rule_point')} | "
            f"{r.get('obfuscation')} | ch={r.get('channel')}"
        )
        print("TITLE:", r.get("title"))
        print("DESC:", r.get("description"))
        print("PRICE:", r.get("price"))
        print("EVIDENCE:", r.get("evidence"))
        print("COPY:", (r.get("phrasing_copy") or "")[:160])
        print("SRC:", r.get("source_policy_url"))
        print()

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        fields = list(sample[0].keys()) if sample else []
        with args.out.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(sample)
        print("saved", args.out)


if __name__ == "__main__":
    main()
