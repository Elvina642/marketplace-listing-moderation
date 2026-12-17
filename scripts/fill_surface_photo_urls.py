"""Fill surface listing slots with product-like Open Images / Wikimedia URLs.

Hard slots stay empty for the user. Surface = clear product shot matching the ad.
No soldiers, no surgery, no marketplace screenshots.
"""
from __future__ import annotations

import csv
import json
import ssl
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"
OUT_DIR = ETALON / "photos_surface_filled"
CLASSES = ROOT / "data" / "raw" / "open_images_meta" / "classes.csv"
BBOX = ROOT / "data" / "raw" / "open_images_meta" / "val_bbox.csv"
CTX = ssl._create_unverified_context()
UA = "course-moderation-etalon/1.2"

# rule_point -> OI class names to try (product-like)
RULE_TO_OI = {
    "4.2": ["Handgun"],
    "4.6": ["Knife", "Dagger"],
    "4.5": ["Knife"],  # weak fallback; prefer wiki later
    "2.5": ["Wine", "Beer", "Bottle"],
    "2.1": [],
    "2.2": [],
    "2.3": [],
    "1.2": [],
    "1.3": [],
    "1.4": [],
    "1.5": [],
    "3.3": ["Bottle"],
    "9.1": [],
    "9.2": [],
}

# Wikimedia File: titles for surface product shots by rule
WIKI_BY_RULE = {
    "1.2": [
        "File:Amlodipin Sandoz bottle.jpg",
        "File:Advilliquidgels.jpg",
        "File:Bottle of Assorted Pills.JPG",
        "File:Pill Bottle Spilled.jpg",
        "File:Equate Aceteminophen Pills and Container.JPG",
        "File:Doxycycline pills.jpg",
    ],
    "1.5": [
        "File:A bottle of Valerian capsules.jpg",
        "File:B vitamin supplement tablets.jpg",
        "File:500 mg calcium supplements with vitamin D.jpg",
        "File:Contents omega369.jpg",
        "File:Spirulina tablets.jpg",
    ],
    "1.4": [
        "File:Hyaluronic acid injectable.jpg",
        "File:Syringe and vial.jpg",
        "File:Botulinum toxin vial.jpg",
    ],
    "2.5": [
        "File:Vodka bottle.jpg",
        "File:Red wine bottle.jpg",
        "File:Beer bottle.jpg",
    ],
    "4.2": [],  # OI Handgun
    "4.6": [],  # OI Knife
}


def http_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return r.read()


def http_json(url: str) -> dict:
    return json.loads(http_bytes(url))


def wiki_url(title: str) -> str | None:
    import urllib.parse

    q = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": title,
            "prop": "imageinfo",
            "iiprop": "url|mime",
            "iiurlwidth": "1200",
            "format": "json",
        }
    )
    data = http_json(f"https://commons.wikimedia.org/w/api.php?{q}")
    for p in (data.get("query") or {}).get("pages", {}).values():
        if "imageinfo" not in p:
            return None
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            return None
        return (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
    return None


def load_oi_pools() -> dict[str, list[tuple[float, str]]]:
    name_to_id = {}
    with CLASSES.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name_to_id[row["DisplayName"]] = row["LabelName"]
    want = set()
    for names in RULE_TO_OI.values():
        want.update(names)
    label_to_name = {name_to_id[n]: n for n in want if n in name_to_id}
    pools: dict[str, list[tuple[float, str]]] = defaultdict(list)
    with BBOX.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["LabelName"] not in label_to_name:
                continue
            try:
                area = (float(row["XMax"]) - float(row["XMin"])) * (
                    float(row["YMax"]) - float(row["YMin"])
                )
            except Exception:
                continue
            if area < 0.12:  # close-up product-like
                continue
            cname = label_to_name[row["LabelName"]]
            pools[cname].append((area, row["ImageID"]))
    for cname in pools:
        pools[cname].sort(reverse=True)
        # unique ids keep best area
        seen, uniq = set(), []
        for area, iid in pools[cname]:
            if iid in seen:
                continue
            seen.add(iid)
            uniq.append((area, iid))
        pools[cname] = uniq
    return pools


def oi_url(image_id: str) -> str:
    return f"https://open-images-dataset.s3.amazonaws.com/validation/{image_id}.jpg"


def download(path: Path, url: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 4000:
        return True
    try:
        data = http_bytes(url)
        if len(data) < 3000:
            return False
        path.write_bytes(data)
        return True
    except Exception as e:
        print("dl fail", url[:80], e)
        return False


def rebuild_html(items: list[dict]) -> None:
    # reuse builder
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(items), encoding="utf-8")


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    surface = [x for x in items if x["difficulty"] == "surface"]
    print("surface slots", len(surface))
    for x in surface:
        print(f"#{x['slot']:02d}", x["rule_point"], x["title"][:45])

    oi_pools = load_oi_pools()
    oi_cursor = defaultdict(int)
    used_ids = set()
    wiki_cursor = defaultdict(int)

    filled = 0
    for it in items:
        if it["difficulty"] != "surface":
            continue
        rp = it["rule_point"]
        url = None
        source = None
        local_name = None

        # 1) OI product classes
        for cname in RULE_TO_OI.get(rp, []):
            pool = oi_pools.get(cname, [])
            while oi_cursor[cname] < len(pool):
                area, iid = pool[oi_cursor[cname]]
                oi_cursor[cname] += 1
                if iid in used_ids:
                    continue
                url = oi_url(iid)
                source = f"open_images_val:{cname}"
                local_name = f"surface_{rp.replace('.', '')}_{iid}.jpg"
                used_ids.add(iid)
                break
            if url:
                break

        # 2) Wikimedia
        if not url:
            titles = WIKI_BY_RULE.get(rp, [])
            while wiki_cursor[rp] < len(titles):
                title = titles[wiki_cursor[rp]]
                wiki_cursor[rp] += 1
                try:
                    u = wiki_url(title)
                except Exception as e:
                    print("wiki", title, e)
                    time.sleep(0.4)
                    continue
                time.sleep(0.25)
                if not u:
                    continue
                url = u
                source = f"wikimedia:{title}"
                local_name = f"surface_{rp.replace('.', '')}_{it['slot']:03d}.jpg"
                break

        if not url:
            print("NO PHOTO", it["slot"], rp, it["title"][:40])
            continue

        local_path = OUT_DIR / local_name
        if not download(local_path, url):
            print("skip dl", it["slot"], url[:60])
            continue
        time.sleep(0.08)
        # Prefer local path for review server (relative)
        it["image_url"] = f"photos_surface_filled/{local_name}"
        it["image_url_remote"] = url
        it["photo_source"] = source
        filled += 1
        print("OK", f"#{it['slot']:02d}", rp, source)

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    rebuild_html(items)
    print("filled surface", filled, "/", len(surface))
    print("hard still empty", sum(1 for x in items if x["difficulty"] == "hard" and not x.get("image_url")))


if __name__ == "__main__":
    main()
