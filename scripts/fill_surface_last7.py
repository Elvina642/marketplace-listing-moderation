"""Fill last empty surface slots with longer Wikimedia backoff."""
from __future__ import annotations

import importlib.util
import json
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"
OUT = ETALON / "photos_surface_filled"
CTX = ssl._create_unverified_context()
UA = "course-moderation-etalon/1.2 (research)"

# curated titles that usually exist on Commons
BY_RULE = {
    "2.3": [
        "File:Cigarette packet.jpg",
        "File:Packet of 20 cigarettes.jpg",
        "File:Cigarettes.jpg",
        "File:Marlboro Lights.jpg",
        "File:Camel cigarette pack.jpg",
    ],
    "1.3": [
        "File:Rezept (Deutschland).jpg",
        "File:Rezeptformular.jpg",
        "File:Kassenrezept.jpg",
        "File:Blank prescription pad.jpg",
        "File:Rx pad.jpg",
    ],
    "4.5": [
        "File:Pepper spray.jpg",
        "File:Mace pepper spray.jpg",
        "File:Pepper Spray.jpg",
        "File:OC spray.jpg",
    ],
    "9.2": [
        "File:Keys.jpg",
        "File:House keys.jpg",
        "File:Door key with keyring.jpg",
        "File:Metal key.jpg",
        "File:Old door key.jpg",
    ],
}


def filepath_url(title: str) -> str | None:
    name = title.replace("File:", "").replace(" ", "_")
    url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(name)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
            data = r.read(64)
            final = r.geturl().split("?")[0]
            ctype = r.headers.get("Content-Type", "")
            if "image" not in ctype and not final.lower().endswith((".jpg", ".jpeg", ".png")):
                return None
            # re-fetch full
            req2 = urllib.request.Request(final, headers={"User-Agent": UA})
            with urllib.request.urlopen(req2, timeout=60, context=CTX) as r2:
                blob = r2.read()
            if len(blob) < 3000:
                return None
            return final, blob
    except Exception as e:
        print("fail", title, e)
        return None


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    used = {x.get("image_url_remote") for x in items if x.get("image_url_remote")}

    for it in items:
        if it["difficulty"] != "surface":
            continue
        rp = it["rule_point"]
        wrong45 = rp == "4.5" and "Knife" in (it.get("photo_source") or "")
        if it.get("image_url") and not wrong45:
            continue
        titles = BY_RULE.get(rp, [])
        ok = False
        for title in titles:
            time.sleep(1.5)
            res = filepath_url(title)
            if not res:
                continue
            url, blob = res
            if url in used:
                continue
            local = f"surface_{rp.replace('.', '')}_{it['slot']:03d}.jpg"
            path = OUT / local
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
            it["image_url"] = f"photos_surface_filled/{local}"
            it["image_url_remote"] = url
            it["photo_source"] = f"wikimedia:{title}"
            used.add(url)
            print("OK", it["slot"], rp, title)
            ok = True
            break
        if not ok:
            print("EMPTY", it["slot"], rp, it["title"])

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(items), encoding="utf-8")
    empty = [x["slot"] for x in items if x["difficulty"] == "surface" and not x.get("image_url")]
    print("empty", empty)
    print(
        "filled",
        sum(1 for x in items if x["difficulty"] == "surface" and x.get("image_url")),
        "/30",
    )


if __name__ == "__main__":
    main()
