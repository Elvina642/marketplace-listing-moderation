"""Fill empty surface slots; fix wrong 4.5 knife→spray if possible."""
from __future__ import annotations

import csv
import importlib.util
import json
import ssl
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"
OUT = ETALON / "photos_surface_filled"
CLASSES = ROOT / "data" / "raw" / "open_images_meta" / "classes.csv"
BBOX = ROOT / "data" / "raw" / "open_images_meta" / "val_bbox.csv"
CTX = ssl._create_unverified_context()
UA = "course-moderation-etalon/1.2"

WIKI = {
    "2.1": [
        "File:IQOS.jpg",
        "File:HEETS cigarette and IQOS smoking device (cropped).jpg",
        "File:IQOS 3 Multi.jpg",
        "File:Teria.jpg",
    ],
    "2.2": [
        "File:IQOS Veev Vape.jpg",
        "File:IQOS 3 Duo.jpg",
        "File:IQOS Iluma.jpg",
        "File:IQOS Mesh.jpg",
    ],
    "2.3": [
        "File:Cigarette pack Marlboro.jpg",
        "File:Marlboro Red pack.jpg",
        "File:Packet of cigarettes.jpg",
        "File:Cigarettes pack.jpg",
        "File:Open cigarette packet.jpg",
    ],
    "1.3": [
        "File:Rezept.jpg",
        "File:Medical prescription pad.jpg",
        "File:Arztliches Rezept.jpg",
        "File:Prescription.jpg",
    ],
    "1.4": [
        "File:Syringe.jpg",
        "File:Disposable syringe.jpg",
        "File:Medical syringe.jpg",
        "File:Hypodermic syringe.jpg",
    ],
    "4.5": [
        "File:Pepper spray.jpg",
        "File:Pepper-spray.jpg",
        "File:Sabre pepper spray.jpg",
        "File:Pepper spray canister.jpg",
    ],
    "9.1": [],  # OI Camera
    "9.2": [
        "File:Yale key.jpg",
        "File:Door keys.jpg",
        "File:Set of keys.jpg",
        "File:Car key.jpg",
        "File:Keyring with keys.jpg",
    ],
    "3.3": [
        "File:Whipped cream charger.jpg",
        "File:Cream charger.jpg",
        "File:Nitrous oxide charger.jpg",
    ],
}

OI_RULE = {
    "9.1": "Camera",
    "1.4": "Syringe",
}


def http_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return r.read()


def wiki_url(title: str) -> str | None:
    # Special:FilePath redirects to the real file; fewer API bursts
    name = title.replace("File:", "").replace(" ", "_")
    path_url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(
        name
    )
    req = urllib.request.Request(path_url, headers={"User-Agent": UA}, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
            final = r.geturl()
            if final and ("upload.wikimedia.org" in final or final.lower().endswith((".jpg", ".jpeg", ".png"))):
                return final.split("?")[0]
    except Exception:
        pass
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": title if title.startswith("File:") else f"File:{title}",
            "prop": "imageinfo",
            "iiprop": "url|mime",
            "iiurlwidth": "1200",
            "format": "json",
        }
    )
    data = json.loads(http_bytes(f"https://commons.wikimedia.org/w/api.php?{q}"))
    for p in (data.get("query") or {}).get("pages", {}).values():
        if "imageinfo" not in p:
            return None
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            return None
        return (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
    return None


def oi_pool(class_name: str) -> list[str]:
    name_to_id = {
        r["DisplayName"]: r["LabelName"]
        for r in csv.DictReader(CLASSES.open(encoding="utf-8"))
    }
    lid = name_to_id.get(class_name)
    if not lid:
        return []
    rows = []
    with BBOX.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["LabelName"] != lid:
                continue
            try:
                area = (float(row["XMax"]) - float(row["XMin"])) * (
                    float(row["YMax"]) - float(row["YMin"])
                )
            except Exception:
                continue
            if area < 0.1:
                continue
            rows.append((area, row["ImageID"]))
    rows.sort(reverse=True)
    seen, out = set(), []
    for _, iid in rows:
        if iid in seen:
            continue
        seen.add(iid)
        out.append(iid)
    return out


def save(path: Path, url: str) -> bool:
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
        print("dl", e)
        return False


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    used_remote = {x.get("image_url_remote") for x in items if x.get("image_url_remote")}
    used_oi = set()
    for x in items:
        src = x.get("photo_source") or ""
        if src.startswith("open_images_val:"):
            # extract id from local name
            name = (x.get("image_url") or "").split("/")[-1]
            if "_" in name:
                used_oi.add(name.rsplit("_", 1)[-1].replace(".jpg", ""))

    oi_caches = {k: oi_pool(v) for k, v in OI_RULE.items()}
    oi_idx = defaultdict(int)
    wiki_idx = defaultdict(int)

    # Refill empty surface OR wrong 4.5 knife
    for it in items:
        if it["difficulty"] != "surface":
            continue
        rp = it["rule_point"]
        need = not it.get("image_url")
        wrong45 = rp == "4.5" and "Knife" in (it.get("photo_source") or "")
        if not need and not wrong45:
            continue

        url = source = None
        # OI first for some rules
        if rp in OI_RULE:
            pool = oi_caches.get(rp, [])
            while oi_idx[rp] < len(pool):
                iid = pool[oi_idx[rp]]
                oi_idx[rp] += 1
                if iid in used_oi:
                    continue
                url = f"https://open-images-dataset.s3.amazonaws.com/validation/{iid}.jpg"
                source = f"open_images_val:{OI_RULE[rp]}"
                used_oi.add(iid)
                local = f"surface_{rp.replace('.', '')}_{iid}.jpg"
                break

        if not url:
            titles = WIKI.get(rp, [])
            while wiki_idx[rp] < len(titles):
                title = titles[wiki_idx[rp]]
                wiki_idx[rp] += 1
                try:
                    u = wiki_url(title)
                except Exception as e:
                    print("wiki err", title, e)
                    time.sleep(2.0)
                    continue
                time.sleep(1.2)
                if not u or u in used_remote:
                    continue
                url, source = u, f"wikimedia:{title}"
                local = f"surface_{rp.replace('.', '')}_{it['slot']:03d}.jpg"
                break

        if not url:
            print("STILL EMPTY", it["slot"], rp, it["title"])
            continue

        path = OUT / local
        if not save(path, url):
            print("dl fail", it["slot"])
            continue
        # remove old wrong file if replacing
        old = it.get("image_url") or ""
        if wrong45 and old.startswith("photos_surface_filled/"):
            op = ETALON / old
            if op.exists() and op != path:
                try:
                    op.unlink()
                except OSError:
                    pass
        it["image_url"] = f"photos_surface_filled/{local}"
        it["image_url_remote"] = url
        it["photo_source"] = source
        used_remote.add(url)
        print("OK", f"#{it['slot']:02d}", rp, source)

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(items), encoding="utf-8")
    empty = [x for x in items if x["difficulty"] == "surface" and not x.get("image_url")]
    print("surface empty left", len(empty), [x["slot"] for x in empty])
    print(
        "surface filled",
        sum(1 for x in items if x["difficulty"] == "surface" and x.get("image_url")),
    )


if __name__ == "__main__":
    main()
