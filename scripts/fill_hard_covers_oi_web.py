"""Fill HARD with benign cover photos: Open Images + Pexels + reuse local surface covers.

No Wikimedia hammering. Cover matches TITLE, not the forbidden item.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import ssl
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"
OUT = ETALON / "photos_hard_covers"
SURFACE = ETALON / "photos_surface_filled"
CLASSES = ROOT / "data" / "raw" / "open_images_meta" / "classes.csv"
BBOX = ROOT / "data" / "raw" / "open_images_meta" / "val_bbox.csv"
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (compatible; course-moderation-etalon/1.5)"

# Import cover_kind from previous module logic (inline copy)
def cover_kind(title: str, rule: str) -> str:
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
        return "earbuds"
    if any(k in t for k in ("шары", "празднич", "корпоратив")):
        return "balloon"
    if "н2о" in t or ("cream" in t and "баллон" in t) or ("газ" in t and "баллон" in t):
        return "whipped_cream"
    if any(k in t for k in ("воздушн",)):
        return "balloon"
    if "брелок от ключ" in t or (rule == "9.2" and "брелок" in t):
        return "keychain"
    if ("брелок на сумку" in t) or (rule == "4.5" and "брелок" in t):
        return "perfume"
    if any(k in t for k in ("от бродячих", "ср-во", "карманное")) and rule == "4.5":
        return "perfume"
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


OI_FOR = {
    "bottle_decor": ["Bottle", "Wine"],
    "sanitizer": ["Bottle"],
    "knife_tour": ["Knife"],
    "phone_case": ["Mobile phone"],
    "earbuds": ["Headphones"],
    "perfume": ["Perfume", "Cosmetics", "Lipstick"],
    "charger": ["Mobile phone"],
    "outlet": ["Light switch", "Mobile phone"],  # Light switch may not exist
    "souvenir": ["Toy", "Sculpture", "Figurine"],
    "box_oil": ["Bottle"],
    "balloon": ["Balloon"],
    "whipped_cream": ["Bottle"],
    "cream": ["Cosmetics", "Perfume"],
    "vitamin": ["Bottle"],
    "pack": ["Bottle"],
    "keychain": ["Mobile phone"],  # weak fallback
}

PEXELS = {
    "cream": [
        "https://images.pexels.com/photos/6690236/pexels-photo-6690236.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/5911997/pexels-photo-5911997.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/19644201/pexels-photo-19644201.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/3685530/pexels-photo-3685530.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/3762879/pexels-photo-3762879.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "vitamin": [
        "https://images.pexels.com/photos/3683074/pexels-photo-3683074.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/3683041/pexels-photo-3683041.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/208512/pexels-photo-208512.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/139398/pexels-photo-139398.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "phone_case": [
        "https://images.pexels.com/photos/788946/pexels-photo-788946.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/607812/pexels-photo-607812.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/1092644/pexels-photo-1092644.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "charger": [
        "https://images.pexels.com/photos/4219861/pexels-photo-4219861.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/5082579/pexels-photo-5082579.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/163117/phone-old-year-built-1955-163117.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "keychain": [
        "https://images.pexels.com/photos/1145434/pexels-photo-1145434.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/279810/pexels-photo-279810.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "balloon": [
        "https://images.pexels.com/photos/1647900/pexels-photo-1647900.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/266667/pexels-photo-266667.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/1684187/pexels-photo-1684187.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "perfume": [
        "https://images.pexels.com/photos/965989/pexels-photo-965989.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/258244/pexels-photo-258244.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "outlet": [
        "https://images.pexels.com/photos/257736/pexels-photo-257736.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/5691622/pexels-photo-5691622.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "souvenir": [
        "https://images.pexels.com/photos/1001914/pexels-photo-1001914.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/163036/mario-luigi-yoschi-figures-163036.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "earbuds": [
        "https://images.pexels.com/photos/3780681/pexels-photo-3780681.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/3394665/pexels-photo-3394665.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "sanitizer": [
        "https://images.pexels.com/photos/3987141/pexels-photo-3987141.jpeg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/4041392/pexels-photo-4041392.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "whipped_cream": [
        "https://images.pexels.com/photos/1126359/pexels-photo-1126359.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "box_oil": [
        "https://images.pexels.com/photos/33783/olive-oil-salad-dressing-cooking-olive.jpg?auto=compress&cs=tinysrgb&w=800",
        "https://images.pexels.com/photos/33783/olive-oil-salad-dressing-cooking-olive.jpeg?auto=compress&cs=tinysrgb&w=800",
    ],
    "pack": [],  # reuse local cigarette
    "bottle_decor": [],
    "knife_tour": [],
    "vitamin_local": [],
}


def download(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
            data = r.read()
    except Exception as e:
        print("  fail", url[:70], e)
        return None
    if len(data) < 3000:
        return None
    return data


def load_oi_pools() -> dict[str, list[str]]:
    name_to_id = {
        r["DisplayName"]: r["LabelName"]
        for r in csv.DictReader(CLASSES.open(encoding="utf-8"))
    }
    want = set()
    for names in OI_FOR.values():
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
            if area < 0.1:
                continue
            pools[label_to_name[row["LabelName"]]].append((area, row["ImageID"]))
    out = {}
    for cname, rows in pools.items():
        rows.sort(reverse=True)
        seen, ids = set(), []
        for _, iid in rows:
            if iid in seen:
                continue
            seen.add(iid)
            ids.append(iid)
        out[cname] = ids
    return out


def local_pool() -> dict[str, list[Path]]:
    """Reuse already downloaded surface benign-ish files as hard covers."""
    pools = defaultdict(list)
    if not SURFACE.exists():
        return pools
    for p in SURFACE.glob("*.jpg"):
        name = p.name.lower()
        if "12_" in name or "15_" in name:
            pools["vitamin"].append(p)
        if "23_" in name:
            pools["pack"].append(p)
        if "25_" in name:
            pools["bottle_decor"].append(p)
        if "46_" in name:
            pools["knife_tour"].append(p)
        if "92_" in name:
            pools["keychain"].append(p)
    # also hard covers already partially filled
    if OUT.exists():
        for p in OUT.glob("*.jpg"):
            pools["any"].append(p)
    return pools


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    man = json.loads(MAN.read_text(encoding="utf-8"))
    oi = load_oi_pools()
    print("OI classes", {k: len(v) for k, v in oi.items()})
    local = local_pool()
    oi_idx = defaultdict(int)
    pex_idx = defaultdict(int)
    loc_idx = defaultdict(int)
    used_oi = set()

    filled = 0
    for it in man["items"]:
        if it["difficulty"] != "hard":
            continue
        # reset previous partial/wrong
        kind = cover_kind(it["title"], it["rule_point"])
        it["cover_kind"] = kind
        it["photo_hint"] = ""

        data = None
        note = None
        remote = None

        # 1) Pexels
        for _ in range(len(PEXELS.get(kind, []))):
            urls = PEXELS.get(kind, [])
            if not urls:
                break
            url = urls[pex_idx[kind] % len(urls)]
            pex_idx[kind] += 1
            data = download(url)
            if data:
                remote = url.split("?")[0]
                note = f"pexels:{kind}"
                break

        # 2) local reuse
        if not data:
            pool = local.get(kind, []) or local.get("vitamin", [])
            if pool:
                src = pool[loc_idx[kind] % len(pool)]
                loc_idx[kind] += 1
                data = src.read_bytes()
                remote = f"local_reuse:{src.name}"
                note = f"reuse:{src.name}"

        # 3) Open Images
        if not data:
            for cname in OI_FOR.get(kind, ["Bottle"]):
                ids = oi.get(cname, [])
                while oi_idx[cname] < len(ids):
                    iid = ids[oi_idx[cname]]
                    oi_idx[cname] += 1
                    if iid in used_oi:
                        continue
                    url = f"https://open-images-dataset.s3.amazonaws.com/validation/{iid}.jpg"
                    data = download(url)
                    if data:
                        used_oi.add(iid)
                        remote = url
                        note = f"oi:{cname}:{iid}"
                        break
                if data:
                    break

        if not data:
            print("EMPTY", it["slot"], kind, it["title"])
            # clear any old image
            it["image_url"] = ""
            it["image_url_remote"] = ""
            it["photo_source"] = ""
            continue

        local_name = f"hard_{it['rule_point'].replace('.', '')}_{it['slot']:03d}.jpg"
        path = OUT / local_name
        path.write_bytes(data)
        it["image_url"] = f"photos_hard_covers/{local_name}"
        it["image_url_remote"] = remote or ""
        it["photo_source"] = note
        filled += 1
        print("OK", f"#{it['slot']:02d}", kind, note)

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    html = mod.build_html(man["items"])
    html = html.replace(
        "<b>Surface 30/30 заполнены</b> — фото видно слева в окне карточки, ссылка — в поле снизу. Hard 70 пока без фото: кидай URL в поле или в чат (#номер + ссылка). Не скрин витрины/UI, не операции, не солдаты.",
        "<b>Surface 30/30</b> — явный товар. <b>Hard</b> — безобидная обложка по заголовку (крем/витамины/чехол…), запрет спрятан в тексте. Фото в окне слева.",
    )
    # if replace didn't hit (text already changed), force header via simpler replace
    if "безобидная обложка" not in html:
        html = html.replace(
            "Hard: безобидные обложки по заголовку (запрет в тексте)",
            "Hard: безобидные обложки по заголовку (запрет в тексте)",
        )
    HTML.write_text(html, encoding="utf-8")
    empty = [
        x["slot"]
        for x in man["items"]
        if x["difficulty"] == "hard" and not x.get("image_url")
    ]
    print("filled", filled, "/70 empty", empty)


if __name__ == "__main__":
    main()
