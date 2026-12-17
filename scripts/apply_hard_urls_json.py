# -*- coding: utf-8 -*-
"""Apply hard_urls.json: update only slots with a new image_url; keep others."""
from __future__ import annotations

import json
import re
import ssl
import sys
import urllib.request
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1] / "data" / "etalon_violations_500"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
CTX = ssl._create_unverified_context()


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Downloads" / "hard_urls.json"
    payload = json.loads(src.read_text(encoding="utf-8"))
    updates = {
        int(it["slot"]): it["image_url"].strip()
        for it in payload["items"]
        if (it.get("image_url") or "").strip()
    }
    print("updates", len(updates), "from", src)

    man_path = ROOT / "photo_listings_100_manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    by_slot = {int(it["slot"]): it for it in man["items"]}

    ok: list[tuple] = []
    fail: list[tuple] = []
    skipped_same = 0

    for slot, url in sorted(updates.items()):
        it = by_slot.get(slot)
        if not it:
            fail.append((slot, "no slot"))
            continue
        if it.get("difficulty") != "hard":
            fail.append((slot, f"not hard: {it.get('difficulty')}"))
            continue
        old_remote = (it.get("image_url_remote") or "").strip()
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
            if old_remote == url:
                skipped_same += 1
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
    if html_path.exists():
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
    if arb.exists():
        for slot in updates:
            it = by_slot.get(slot)
            if not it:
                continue
            rel = it.get("image_url") or ""
            src_img = ROOT / rel
            if not src_img.exists():
                continue
            et = it["item_id"]
            for p in arb.glob("*.jpg"):
                if et in p.name or f"photo_{slot:03d}_" in p.name:
                    copyfile(src_img, p)
                    arb_n += 1
                    print("arbiter", p.name, p.stat().st_size)

    print("OK", len(ok), "same_url_as_old", skipped_same)
    for row in ok:
        print(row)
    print("FAIL", len(fail))
    for row in fail:
        print(row)
    print("arbiter copies", arb_n)
    print("kept_old", payload["n"] - len(updates))


if __name__ == "__main__":
    main()
