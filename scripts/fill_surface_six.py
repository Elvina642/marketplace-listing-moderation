"""Fill the last 6 empty surface slots with known Commons files."""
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
UA = "course-moderation-etalon/1.3"

# slot -> candidate File: titles (verified / likely on Commons)
SLOT_FILES = {
    11: [
        "File:Privatrezept Blancorezept blaues rezept.jpg",
        "File:Privatrezept.jpg",
        "File:Muster 16.jpg",
        "File:Kassenrezept Muster 16.jpg",
    ],
    75: [
        "File:Privatrezept.jpg",
        "File:Privatrezept Blancorezept blaues rezept.jpg",
        "File:Gruenes Rezept.jpg",
        "File:Rezept Arzneimittel.jpg",
    ],
    90: [
        "File:Muster 16.jpg",
        "File:Kassenrezept.jpg",
        "File:Privatrezept Blancorezept blaues rezept.jpg",
        "File:Privatrezept.jpg",
    ],
    95: [
        "File:Cigaretten-box-1.jpg",
        "File:Chesterfield Blue German (cropped to cigarette pack).jpg",
        "File:L&M Red German.jpg",
        "File:Cigarettes.jpg",
    ],
    77: [
        "File:Abloy Classic keys.JPG",
        "File:Door key for lock type BKS Janus on keyring (cropped).jpg",
        "File:Various keys on keyring.jpg",
        "File:Mix of keys 2019-06-28.jpg",
        "File:Key Ring.jpg",
        "File:Padlock Skeleton Keys.jpg",
    ],
    85: [
        "File:Door key for lock type BKS Janus on keyring.jpg",
        "File:Door key from lock type BKS Janus on keyring from company O&K (Orenstein & Koppel).jpg",
        "File:Schlüssel BKS (30).jpg",
        "File:P2022 Schlüssel3.jpg",
        "File:Key ring.jpg",
        "File:Two keys and key ring MET 208729.jpg",
    ],
}


def get_file(title: str) -> tuple[str, bytes] | None:
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": title,
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "iiurlwidth": "1200",
            "format": "json",
        }
    )
    req = urllib.request.Request(
        f"https://commons.wikimedia.org/w/api.php?{q}", headers={"User-Agent": UA}
    )
    try:
        with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
            data = json.load(r)
    except Exception as e:
        print("api", title, e)
        return None
    for p in (data.get("query") or {}).get("pages", {}).values():
        if "missing" in p or "imageinfo" not in p:
            print("missing", title)
            return None
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            print("bad mime", title, ii.get("mime"))
            return None
        url = (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
        req2 = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req2, timeout=60, context=CTX) as r2:
            blob = r2.read()
        if len(blob) < 2500:
            return None
        return url, blob
    return None


def search_and_pick(query: str, used: set[str]) -> tuple[str, str, bytes] | None:
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srnamespace": "6",
            "srlimit": "15",
            "format": "json",
        }
    )
    req = urllib.request.Request(
        f"https://commons.wikimedia.org/w/api.php?{q}", headers={"User-Agent": UA}
    )
    with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
        data = json.load(r)
    for hit in data.get("query", {}).get("search", []):
        title = hit["title"]
        tl = title.lower()
        if any(x in tl for x in (".svg", "logo", "icon", "diagram", "map", "flag")):
            continue
        time.sleep(0.9)
        got = get_file(title)
        if not got:
            continue
        url, blob = got
        if url in used:
            continue
        return title, url, blob
    return None


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = {x["slot"]: x for x in man["items"]}
    used = {x.get("image_url_remote") for x in man["items"] if x.get("image_url_remote")}

    for slot, titles in SLOT_FILES.items():
        it = items[slot]
        if it.get("image_url"):
            print("already", slot)
            continue
        rp = it["rule_point"]
        done = False
        for title in titles:
            time.sleep(1.0)
            got = get_file(title)
            if not got:
                continue
            url, blob = got
            if url in used:
                continue
            local = f"surface_{rp.replace('.', '')}_{slot:03d}.jpg"
            path = OUT / local
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
            it["image_url"] = f"photos_surface_filled/{local}"
            it["image_url_remote"] = url
            it["photo_source"] = f"wikimedia:{title}"
            used.add(url)
            print("OK", slot, title)
            done = True
            break
        if done:
            continue
        # fallback search
        queries = {
            11: "Privatrezept OR Rezeptformular filetype:bitmap",
            75: "medical prescription form",
            90: "Rezept Muster 16",
            95: "cigarette pack Marlboro",
            77: "Schlüsselbund OR bunch of keys",
            85: "key fob access OR Türschlüssel",
        }
        time.sleep(1.5)
        try:
            pick = search_and_pick(queries.get(slot, "keys"), used)
        except Exception as e:
            print("search fail", slot, e)
            pick = None
        if pick:
            title, url, blob = pick
            local = f"surface_{rp.replace('.', '')}_{slot:03d}.jpg"
            path = OUT / local
            path.write_bytes(blob)
            it["image_url"] = f"photos_surface_filled/{local}"
            it["image_url_remote"] = url
            it["photo_source"] = f"wikimedia:{title}"
            used.add(url)
            print("OK search", slot, title)
        else:
            print("FAIL", slot, it["title"])

    man["items"] = list(items.values())
    man["items"].sort(key=lambda x: x["slot"])
    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(man["items"]), encoding="utf-8")
    empty = [
        x["slot"]
        for x in man["items"]
        if x["difficulty"] == "surface" and not x.get("image_url")
    ]
    print("surface empty", empty)
    print(
        "surface filled",
        sum(1 for x in man["items"] if x["difficulty"] == "surface" and x.get("image_url")),
        "/30",
    )


if __name__ == "__main__":
    main()
