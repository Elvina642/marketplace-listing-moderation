"""Search Commons for remaining surface photo needs; attach first good JPEG."""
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
UA = "course-moderation-etalon/1.2"

QUERIES = {
    "1.3": ["prescription form", "Rezept Arzneimittel", "medical prescription paper"],
    "2.3": ["cigarette pack", "pack of cigarettes", "cigarette packet"],
    "4.5": ["pepper spray canister", "pepper spray", "self defense spray"],
    "9.2": ["door key", "house keys keyring", "metal door key"],
}


def api(params: dict) -> dict:
    q = urllib.parse.urlencode(params)
    req = urllib.request.Request(
        f"https://commons.wikimedia.org/w/api.php?{q}", headers={"User-Agent": UA}
    )
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return json.load(r)


def search_files(query: str, limit: int = 10) -> list[str]:
    data = api(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srnamespace": "6",
            "srlimit": str(limit),
            "format": "json",
        }
    )
    return [x["title"] for x in data.get("query", {}).get("search", [])]


def file_url(title: str) -> str | None:
    data = api(
        {
            "action": "query",
            "titles": title,
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "iiurlwidth": "1200",
            "format": "json",
        }
    )
    for p in (data.get("query") or {}).get("pages", {}).values():
        if "imageinfo" not in p:
            return None
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            return None
        if (ii.get("size") or 0) < 8000 and not ii.get("thumburl"):
            return None
        return (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
    return None


def download(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        data = r.read()
    return data if len(data) >= 3000 else None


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
        queries = QUERIES.get(rp, [])
        done = False
        for q in queries:
            time.sleep(1.2)
            try:
                titles = search_files(q, 12)
            except Exception as e:
                print("search fail", q, e)
                time.sleep(3)
                continue
            print("search", q, "->", len(titles), titles[:3])
            for title in titles:
                # skip diagrams / svg / logos
                tl = title.lower()
                if any(x in tl for x in (".svg", "logo", "icon", "diagram", "map")):
                    continue
                time.sleep(0.8)
                try:
                    url = file_url(title)
                except Exception as e:
                    print("info fail", title, e)
                    time.sleep(2)
                    continue
                if not url or url in used:
                    continue
                try:
                    blob = download(url)
                except Exception as e:
                    print("dl fail", title, e)
                    continue
                if not blob:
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
                done = True
                break
            if done:
                break
        if not done:
            print("EMPTY", it["slot"], rp)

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
        "surface filled",
        sum(1 for x in items if x["difficulty"] == "surface" and x.get("image_url")),
        "/30",
    )


if __name__ == "__main__":
    main()
