# -*- coding: utf-8 -*-
"""Apply more user URLs by listing slot number (incl. empty surface slots)."""
from __future__ import annotations

import json
import re
import ssl
import urllib.request
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1] / "data" / "etalon_violations_500"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
CTX = ssl._create_unverified_context()

UPDATES = {
    99: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQ7AnuKN4N2sfDKQXt_aril5ljuHfXH2YUx2Lnf7QKsDQ&s=10",
    98: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRbFZp0IQXFYuAovJ46EJybH5hF25qN4gGWQ3wAEO140Q&s=10",
    97: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSDkPSl5k8r0a8AZbXu8C8EFY_yQ--mQGBtHj64LTqEBw&s",
    96: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSVkCA92WlIO0wm_bhVdq2tg_pnjAiWlVnn6fRFGkK3HQ&s=10",
    95: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcR7TkVNuNlgfbFAZ_nGGI0EZX9OCtDcAFXrl_YX6fpH9A&s=10",
    92: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQdX_lChHfqk201dUUVNwWmHLTDi71xGnl4-3vesmKPXA&s=10",
}


def ensure_rel(it: dict, slot: int) -> str:
    rel = (it.get("image_url") or "").strip()
    if rel:
        return rel
    rp = str(it.get("rule_point", "x")).replace(".", "")
    diff = it.get("difficulty") or "hard"
    folder = "photos_hard_covers" if diff == "hard" else "photos_surface_filled"
    prefix = "hard" if diff == "hard" else "surface"
    rel = f"{folder}/{prefix}_{rp}_{slot:03d}_u.jpg"
    it["image_url"] = rel
    return rel


def main() -> None:
    man_path = ROOT / "photo_listings_100_manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    by_slot = {int(it["slot"]): it for it in man["items"]}

    ok, fail = [], []
    for slot, url in UPDATES.items():
        it = by_slot.get(slot)
        if not it:
            fail.append((slot, "no slot"))
            continue
        rel = ensure_rel(it, slot)
        dest = ROOT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": UA, "Referer": "https://www.google.com/"}
            )
            with urllib.request.urlopen(req, context=CTX, timeout=60) as r:
                data = r.read()
            if len(data) < 500:
                fail.append((slot, f"too small {len(data)}"))
                continue
            dest.write_bytes(data)
            it["image_url_remote"] = url
            it["photo_source"] = "user:gstatic"
            ok.append(
                (
                    slot,
                    it.get("difficulty"),
                    it.get("rule_point"),
                    (it.get("title") or "")[:40],
                    len(data),
                    rel,
                )
            )
        except Exception as e:  # noqa: BLE001
            fail.append((slot, str(e)))

    man_path.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")

    html_path = ROOT / "photo_listings_100_review.html"
    html = html_path.read_text(encoding="utf-8")
    items_json = json.dumps(man["items"], ensure_ascii=False, separators=(",", ":"))
    new_html, n = re.subn(
        r"const ITEMS = \[.*?\];",
        "const ITEMS = " + items_json + ";",
        html,
        count=1,
        flags=re.S,
    )
    if n != 1:
        raise SystemExit(f"html sync fail {n}")
    html_path.write_text(new_html, encoding="utf-8")

    arb = ROOT / "label_studio" / "arbiter_39_photos"
    arb_n = 0
    for slot in UPDATES:
        it = by_slot[slot]
        src = ROOT / (it.get("image_url") or "")
        if not src.exists():
            continue
        et = it["item_id"]
        for p in arb.glob("*.jpg"):
            if et in p.name or f"photo_{slot:03d}_" in p.name:
                copyfile(src, p)
                arb_n += 1
                print("arbiter", p.name, p.stat().st_size)

    # also refresh photo_100.csv image_path where empty
    csv_path = ROOT / "label_photo_100" / "photo_100.csv"
    if csv_path.exists():
        import csv as csvmod

        rows = list(csvmod.DictReader(csv_path.open(encoding="utf-8")))
        fields = rows[0].keys() if rows else []
        changed = 0
        for row in rows:
            # item_id like photo_099_etalon_0386
            m = re.search(r"photo_(\d+)_", row.get("item_id", ""))
            if not m:
                continue
            slot = int(m.group(1))
            if slot not in UPDATES:
                continue
            it = by_slot[slot]
            rel = it.get("image_url") or ""
            if rel and row.get("image_path") != f"data/etalon_violations_500/{rel}":
                row["image_path"] = f"data/etalon_violations_500/{rel}"
                changed += 1
        with csv_path.open("w", encoding="utf-8", newline="") as f:
            w = csvmod.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("photo_100.csv updated", changed)

    print("OK", len(ok))
    for row in ok:
        print(row)
    print("FAIL", len(fail))
    for row in fail:
        print(row)
    print("arbiter copies", arb_n)


if __name__ == "__main__":
    main()
