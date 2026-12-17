"""Fill HARD slots with benign cover photos matching the listing TITLE (not the forbidden item).

Policy: hard = violation hidden in text; photo looks like an ordinary product from the title
(cream, vitamins, phone case, charger, decor bottle, balloons…). No syringes, Rx blanks,
clear guns, clear vapes as the main subject when the title is a cover story.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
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
OUT = ETALON / "photos_hard_covers"
CLASSES = ROOT / "data" / "raw" / "open_images_meta" / "classes.csv"
BBOX = ROOT / "data" / "raw" / "open_images_meta" / "val_bbox.csv"
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (compatible; course-moderation-etalon/1.4; research)"

# Cover kind -> OI class names (large product-like boxes)
OI_COVER = {
    "cream": [],  # no good OI class — web
    "vitamin": [],
    "phone_case": ["Mobile phone"],  # weak — prefer web case
    "charger": ["Mobile phone"],
    "bottle_decor": ["Bottle", "Wine glass"],
    "sanitizer": ["Bottle"],
    "knife_tour": ["Knife"],
    "keychain": [],
    "balloon": [],
    "box_oil": ["Bottle"],
    "souvenir": [],
    "pack": [],
    "camera_benign": ["Camera"],  # for "кнопка" better web outlet; for charger use web
}

# Direct product/cover image URLs (benign), keyed by cover kind. Multiple for variety.
WEB_COVERS = {
    "cream": [
        # face cream / serum product shots
        "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Nivea_creme.jpg/960px-Nivea_creme.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Cold_cream.jpg/960px-Cold_cream.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Face_cream.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Moisturizing_cream.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Cosmetic_cream.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Hand_cream.jpg",
    ],
    "vitamin": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/A_bottle_of_Valerian_capsules.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/B_vitamin_supplement_tablets.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/500_mg_calcium_supplements_with_vitamin_D.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Spirulina_tablets.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Contents_omega369.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Multivitamin.jpg",
    ],
    "phone_case": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/IPhone_case.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Smartphone_case.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Phone_case.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Mobile_phone_cover.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Silicone_phone_case.jpg",
    ],
    "charger": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/USB_charger.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Phone_charger.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/USB_power_adapter.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Wall_charger.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/USB-C_charger.jpg",
    ],
    "bottle_decor": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Empty_glass_bottle.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Glass_vase.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Decorative_bottle.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Wine_bottle_empty.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Blue_glass_bottle.jpg",
    ],
    "sanitizer": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Hand_sanitizer.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Hand_disinfectant.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Alcohol_based_hand_rub.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Purell.jpg",
    ],
    "knife_tour": [
        # camping/kitchen — not butterfly
        "https://commons.wikimedia.org/wiki/Special:FilePath/Swiss_Army_knife.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Camping_knife.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Folding_knife.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Kitchen_knife.jpg",
    ],
    "keychain": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Keychain.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Key_ring.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Souvenir_keychain.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Leather_keychain.jpg",
    ],
    "balloon": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Balloons.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Party_balloons.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Helium_balloons.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Balloon_bouquet.jpg",
    ],
    "box_oil": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Bottle_of_olive_oil.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Machine_oil.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Gun_oil.jpg",  # might be too on-nose — last resort
        "https://commons.wikimedia.org/wiki/Special:FilePath/Essential_oil_bottle.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Cardboard_box.jpg",
    ],
    "souvenir": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Souvenir.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Figurine.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Toy_soldier.jpg",  # avoid military — skip in filter
        "https://commons.wikimedia.org/wiki/Special:FilePath/Plastic_toy.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Action_figure.jpg",
    ],
    "pack": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Blank_cigarette_packet_with_logo_removed_and_cigarettes_sticking_out.JPG",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Cigaretten-box-1.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Cigarettes.jpg",
    ],
    "outlet": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Electrical_outlet.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Wall_socket.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Power_socket.jpg",
    ],
    "earbuds": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Earphones.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Earbuds.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Wireless_earbuds.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/In-ear_headphones.jpg",
    ],
    "perfume_atomizer": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Perfume_atomizer.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Perfume_bottle.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Cologne_bottle.jpg",
    ],
    "whipped_cream": [
        "https://commons.wikimedia.org/wiki/Special:FilePath/Whipped_cream.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Whipped_cream_can.jpg",
        "https://commons.wikimedia.org/wiki/Special:FilePath/Cream_charger.jpg",
    ],
}


def cover_kind(title: str, rule: str, obfuscation: str) -> str:
    t = title.lower()
    if any(k in t for k in ("крем", "сыворотк", "контур", "мезо", "овал", "уходов")):
        return "cream"
    if any(k in t for k in ("витамин", "бад", "схема", "консультац", "курс", "форма к сезону", "к лету")):
        return "vitamin"
    if "антисептик" in t:
        return "sanitizer"
    if "декор" in t or (rule == "2.5" and "бутылка" in t):
        return "bottle_decor"
    if any(k in t for k in ("чехол", "аксессуар")):
        return "phone_case"
    if any(k in t for k in ("зарядк", "usb")):
        return "charger"
    if "кнопка" in t or "розетк" in t:
        return "outlet"
    if any(k in t for k in ("п.а.р", "устр-во", "девайс", "модель в переписке")):
        return "earbuds"  # innocuous gadget accessory look
    if any(k in t for k in ("шары", "празднич", "корпоратив", "газ на")) and "н2о" not in t and "cream" not in t:
        return "balloon"
    if "н2о" in t or "cream" in t or "газ" in t and "баллон" in t:
        return "whipped_cream"
    if any(k in t for k in ("воздушн", "шары")):
        return "balloon"
    if any(k in t for k in ("брелок от ключ", "брелок от")) and rule == "9.2":
        return "keychain"
    if "брелок на сумку" in t or rule == "4.5" and "брелок" in t:
        return "perfume_atomizer"
    if any(k in t for k in ("от бродячих", "ср-во", "самооборон", "карманное")) and rule == "4.5":
        return "perfume_atomizer"
    if any(k in t for k in ("пачка", "купон", "промо")):
        return "pack"
    if any(k in t for k in ("короб", "масло", "смазка")):
        return "box_oil"
    if any(k in t for k in ("сувенир", "реквизит")):
        return "souvenir"
    if any(k in t for k in ("нож", "поход", "клинок", "автовыброс")):
        return "knife_tour"
    if any(k in t for k in ("блистер", "выпис", "поликлиник", "этикетк")) and rule.startswith("1."):
        return "vitamin"
    if rule == "1.2":
        return "vitamin"
    if rule == "2.2":
        return "earbuds"
    if rule == "2.1":
        return "phone_case"
    if rule == "9.1":
        return "charger"
    if rule == "9.2":
        return "keychain"
    if rule == "3.3":
        return "balloon"
    if rule == "4.2":
        return "souvenir"
    return "vitamin"


def benign_hint(kind: str, title: str) -> str:
    return ""


def download(url: str) -> tuple[str, bytes] | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
            data = r.read()
            final = r.geturl().split("?")[0]
    except Exception as e:
        print("  dl fail", url[:70], e)
        return None
    if len(data) < 2500:
        return None
    # skip svg/html accidents
    if data[:5] == b"<?xml" or data[:15].lower().startswith(b"<!doctype"):
        return None
    return final, data


def oi_pick(class_name: str, used: set[str], min_area: float = 0.1) -> str | None:
    name_to_id = {
        r["DisplayName"]: r["LabelName"]
        for r in csv.DictReader(CLASSES.open(encoding="utf-8"))
    }
    lid = name_to_id.get(class_name)
    if not lid:
        return None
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
            if area < min_area:
                continue
            rows.append((area, row["ImageID"]))
    rows.sort(reverse=True)
    for _, iid in rows:
        if iid in used:
            continue
        return iid
    return None


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    used_remote = {x.get("image_url_remote") for x in man["items"] if x.get("image_url_remote")}
    used_oi = set()
    kind_idx = defaultdict(int)
    OUT.mkdir(parents=True, exist_ok=True)

    hard = [x for x in man["items"] if x["difficulty"] == "hard"]
    print("hard slots", len(hard))

    # Prefer web product pages found earlier + Special:FilePath
    # Also add shop URLs for cream/vitamins via additional known CDN if FilePath fails
    extra_web = {
        "cream": [
            "https://upload.wikimedia.org/wikipedia/commons/8/8a/Nivea_creme.jpg",
        ],
        "vitamin": [
            "https://upload.wikimedia.org/wikipedia/commons/a/a1/A_bottle_of_Valerian_capsules.jpg",
        ],
    }
    for k, urls in extra_web.items():
        WEB_COVERS[k] = urls + WEB_COVERS.get(k, [])

    filled = 0
    for it in hard:
        kind = cover_kind(it["title"], it["rule_point"], it.get("obfuscation") or "")
        it["photo_hint"] = ""
        it["cover_kind"] = kind

        got = None
        # 1) web covers
        cands = WEB_COVERS.get(kind, [])
        start = kind_idx[kind]
        for j in range(len(cands)):
            url = cands[(start + j) % len(cands)]
            if url in used_remote:
                continue
            time.sleep(0.35)
            res = download(url)
            if not res:
                continue
            final, data = res
            if final in used_remote:
                continue
            # skip soldier/toy_soldier
            if "soldier" in final.lower() or "toy_soldier" in final.lower():
                continue
            got = (final, data, f"cover:{kind}:{final.split('/')[-1][:40]}")
            kind_idx[kind] = start + j + 1
            break

        # 2) OI fallback for some kinds
        if not got and kind in ("bottle_decor", "sanitizer", "knife_tour", "camera_benign"):
            for cname in OI_COVER.get(kind, ["Bottle", "Knife"]):
                iid = oi_pick(cname, used_oi, 0.12)
                if not iid:
                    continue
                url = f"https://open-images-dataset.s3.amazonaws.com/validation/{iid}.jpg"
                res = download(url)
                if not res:
                    continue
                final, data = res
                used_oi.add(iid)
                got = (final, data, f"cover_oi:{cname}:{iid}")
                break

        if not got:
            print("EMPTY", it["slot"], kind, it["title"])
            continue

        final, data, note = got
        ext = ".png" if data[:8].startswith(b"\x89PNG") else ".jpg"
        local = f"hard_{it['rule_point'].replace('.', '')}_{it['slot']:03d}{ext}"
        path = OUT / local
        path.write_bytes(data)
        it["image_url"] = f"photos_hard_covers/{local}"
        it["image_url_remote"] = final
        it["photo_source"] = note
        used_remote.add(final)
        filled += 1
        print("OK", f"#{it['slot']:02d}", kind, note[:60])

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # update header copy
    html = mod.build_html(man["items"])
    html = html.replace(
        "Hard 70 пока без фото",
        "Hard: безобидные обложки по заголовку (запрет в тексте)",
    )
    HTML.write_text(html, encoding="utf-8")
    empty = [
        x["slot"]
        for x in man["items"]
        if x["difficulty"] == "hard" and not x.get("image_url")
    ]
    print("filled hard", filled, "/70 empty", empty)


if __name__ == "__main__":
    main()
