"""Fill last 4 surface slots from product-page image URLs found via web search."""
from __future__ import annotations

import importlib.util
import json
import ssl
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"
OUT = ETALON / "photos_surface_filled"
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (compatible; course-moderation-etalon/1.3; research)"

# slot -> (url, source_note) candidates
CANDIDATES = {
    77: [
        (
            "https://www.syntekrfid.com/uploads/202329048/dallas-ibutton-rw19909260f8d1-5873-4803-a159-6a15d5a0f3db.jpg",
            "web:syntekrfid RW1990 product",
        ),
        (
            "https://us-plast.ru/upload/resize_cache/upload/resize_cache/iblock/475/4nzzxo8ur11z3d73v9pgy4zg9gwt8wee/964_680_1d1aa192909a6a2c9abdf125f60843e10/touch_memory_rw1990_chernyy_perezapisyvaemyy.webp",
            "web:us-plast RW1990",
        ),
    ],
    85: [
        # filled below after hrobot fetch; placeholders first
    ],
    90: [
        (
            "https://img.centrmag.ru/catalog/mn09_021221.webp",
            "web:centrmag бланк 107-1/у",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Printed_%E2%84%9A.jpg",
            "web:commons Printed Rx",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Forma_107-1-u.png",
            "web:commons Forma 107-1-u",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Kassenrezept-AT.jpg",
            "web:commons Kassenrezept-AT",
        ),
    ],
    95: [
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Blank_cigarette_packet_with_logo_removed_and_cigarettes_sticking_out.JPG",
            "web:commons blank cigarette pack",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Cigaretten-box-1.jpg",
            "web:commons Cigaretten-box-1",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Chesterfield_Blue_German_(cropped_to_cigarette_pack).jpg",
            "web:commons Chesterfield pack",
        ),
    ],
}


def download(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
            data = r.read()
            final = r.geturl()
    except Exception as e:
        print("fail", url[:90], e)
        return None
    if len(data) < 2000:
        print("tiny", url[:90], len(data))
        return None
    return data


def ext_for(url: str, data: bytes) -> str:
    u = url.lower()
    if u.endswith(".png") or data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if u.endswith(".webp") or data[:4] == b"RIFF":
        return ".webp"
    return ".jpg"


def main():
    # second key from hrobot if available via CLI arg file — set in CANDIDATES
    # try common shop CDN patterns
    CANDIDATES[85] = [
        (
            "https://www.syntekrfid.com/uploads/202329048/dallas-ibutton-rw19909260f8d1-5873-4803-a159-6a15d5a0f3db.jpg",
            "web:syntekrfid RW1990 (alt color page later)",
        ),
        (
            "https://us-plast.ru/upload/resize_cache/upload/resize_cache/iblock/475/4nzzxo8ur11z3d73v9pgy4zg9gwt8wee/964_680_1d1aa192909a6a2c9abdf125f60843e10/touch_memory_rw1990_chernyy_perezapisyvaemyy.webp",
            "web:us-plast RW1990",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Abloy_Classic_keys.JPG",
            "web:commons Abloy keys product-like",
        ),
        (
            "https://commons.wikimedia.org/wiki/Special:FilePath/Door_key_for_lock_type_BKS_Janus_on_keyring_(cropped).jpg",
            "web:commons door key",
        ),
    ]

    man = json.loads(MAN.read_text(encoding="utf-8"))
    by_slot = {x["slot"]: x for x in man["items"]}
    used = {x.get("image_url_remote") for x in man["items"] if x.get("image_url_remote")}

    for slot, cands in CANDIDATES.items():
        it = by_slot[slot]
        if it.get("image_url"):
            print("already", slot)
            continue
        ok = False
        for url, note in cands:
            if url in used:
                continue
            data = download(url)
            if not data:
                continue
            # resolve final url for Special:FilePath
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
                    final = r.geturl().split("?")[0]
                    data = r.read()
            except Exception as e:
                print("reget fail", e)
                continue
            if len(data) < 2000:
                continue
            ext = ext_for(final, data)
            local = f"surface_{it['rule_point'].replace('.', '')}_{slot:03d}{ext}"
            path = OUT / local
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            it["image_url"] = f"photos_surface_filled/{local}"
            it["image_url_remote"] = final
            it["photo_source"] = note
            used.add(url)
            used.add(final)
            print("OK", slot, note, final[:80])
            ok = True
            break
        if not ok:
            print("FAIL", slot)

    man["items"] = sorted(by_slot.values(), key=lambda x: x["slot"])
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
    print("empty", empty)
    print(
        "filled",
        sum(1 for x in man["items"] if x["difficulty"] == "surface" and x.get("image_url")),
        "/30",
    )


if __name__ == "__main__":
    main()
