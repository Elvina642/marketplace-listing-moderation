# -*- coding: utf-8 -*-
"""Apply user-provided hard-slot image URLs by listing slot number."""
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
    15: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTBeuK1MV8wBgILwGJ64GDtXwLdStzy6i1_iAB0wnI55Q&s=10",
    20: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSmAlZpTyVIA3D1DpCqFoDp6qDwKAaIQQTZU8kQURfT8A&s=10",
    21: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTq8PQXD55Bc5B5aZLF87J1CQmiQ2KFJI0KbuiQJ-4fYg&s=10",
    25: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSDYPUducyzNfVPx6j14WbUhrBR9ZXkvbl0hJl5EERBPw&s=10",
    28: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTYYNSXHT-CO0deW2IkuvZ6UV_Wd-Z-IQVWlCY2hlDcmA&s=10",
    31: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSyk8Ht7BJ5HTNkuehwjd9-E7BxUjPjDYWPRzvb6n1acw&s=10",
    36: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSNhvdSblx6rYK0pOrorCh_EkHYJYEzIkoUpVZX-PqREQ&s=10",
    48: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTMDuYMNe4IeaXQL-TmNMB4zvo5WAJGYzx3H8BcYQjXNg&s",
    51: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRc7r78gGGePuuQOj_tWMIlPFZ_7CtUAackkMl-tvxDbQ&s=10",
    69: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQUYcoYF_LlKgSefx94ITQMfHcevAD8vl7H60-zRWrfwA&s",
    70: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQF12GK-gcf5DYODtOntVTY5CUyiPXQa44ikS3b7BW76g&s",
    71: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRRJ71UsTE9es6wjNoKDPHR6IGhn8WB0X5r0QRS2F-2kA&s=10",
    94: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRPMttdDG0UDzj8Yliaon02xvlHR2DlWh6nNZqEgwcBjg&s=10",
}


def main() -> None:
    man_path = ROOT / "photo_listings_100_manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    by_slot = {int(it["slot"]): it for it in man["items"]}

    ok: list[tuple] = []
    fail: list[tuple] = []

    for slot, url in UPDATES.items():
        it = by_slot.get(slot)
        if not it:
            fail.append((slot, "no slot"))
            continue
        if it.get("difficulty") != "hard":
            fail.append((slot, f"not hard: {it.get('difficulty')}"))
            continue
        rel = (it.get("image_url") or "").strip()
        if not rel:
            rp = str(it.get("rule_point", "x")).replace(".", "")
            rel = f"photos_hard_covers/hard_{rp}_{slot:03d}_u.jpg"
            it["image_url"] = rel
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
                    it["slot_id"],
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
        rel = it.get("image_url") or ""
        src = ROOT / rel
        if not src.exists():
            continue
        et = it["item_id"]
        for p in arb.glob("*.jpg"):
            if et in p.name or f"photo_{slot:03d}_" in p.name:
                copyfile(src, p)
                arb_n += 1
                print("arbiter", p.name, p.stat().st_size)

    print("OK", len(ok))
    for row in ok:
        print(row)
    print("FAIL", len(fail))
    for row in fail:
        print(row)
    print("arbiter copies", arb_n)


if __name__ == "__main__":
    main()
