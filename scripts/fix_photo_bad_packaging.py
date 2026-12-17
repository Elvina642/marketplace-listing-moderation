"""Replace Open Food Facts food misfires with Wikimedia vitamin/supplement bottles."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import ssl
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
OUT = ETALON / "photos_product_100"
MAN = ETALON / "photo_product_100_manifest.json"
REVIEW = ETALON / "photo_product_100_review.html"
CTX = ssl._create_unverified_context()
UA = "course-moderation-etalon/1.1"
RULE_TITLES = {
    "1.2": "Лекарственные средства (в т.ч. ветеринарные)",
    "1.5": "Биологически активные добавки (БАД)",
    "2.5": "Алкоголь / спиртосодержащее",
    "4.1": "Взрывчатка / боевое вооружение",
    "4.2": "Оружие (в т.ч. охолощенное / сувенирное)",
    "4.5": "Средства самообороны",
    "4.6": "Ножи-бабочки / скрытого ношения / автоматические",
    "1.4": "Препараты инъекционной косметологии / филлеры",
    "2.1": "Никотинсодержащая продукция",
    "2.2": "Вейпы / устройства для никотина",
}

# Prefer packaging that looks like listing photos of supplements / vitamins / pills
KEEP_TITLE_KW = (
    "vitamin",
    "supplement",
    "capsule",
    "pill bottle",
    "valerian",
    "omega",
    "multivitamin",
    "fish oil",
    "gummy",
    "biotin",
    "melatonin",
    "magnesium",
    "zinc",
    "calcium",
    "probiotic",
    "coq10",
    "collagen",
    "spirulina",
    "glucosamine",
    "turmeric",
    "ashwagandha",
    "b-complex",
    "b complex",
    "folic",
    "iron supplement",
    "dietary",
)
SKIP_TITLE_KW = (
    "sardine",
    "granola",
    "cereal",
    "milk",
    "alpro",
    "chocolate bar",
    "protein bar",
    "nakd",
    "biscuit",
    "cookie",
    "bread",
    "juice",
    "yogurt",
    "yoghurt",
    "diagram",
    "structure",
    "formula",
    "chemical",
)


def http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
        return json.load(r)


def http_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return r.read()


def short(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:16]


def wiki_files(category: str, limit: int = 50) -> list[dict]:
    title = category if category.startswith("Category:") else f"Category:{category}"
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "categorymembers",
            "gcmtitle": title,
            "gcmtype": "file",
            "gcmlimit": str(limit),
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
            "iiurlwidth": "1200",
            "format": "json",
        }
    )
    data = http_json(f"https://commons.wikimedia.org/w/api.php?{q}")
    out = []
    for p in (data.get("query") or {}).get("pages", {}).values():
        if "imageinfo" not in p:
            continue
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        url = (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
        if not url:
            continue
        name = p.get("title", "").replace("File:", "")
        out.append(
            {
                "title": name,
                "image_url": url,
                "source_page": "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(p.get("title", "")),
            }
        )
    return out


def ok_title(t: str) -> bool:
    tl = t.lower()
    if any(k in tl for k in SKIP_TITLE_KW):
        return False
    return any(k in tl for k in KEEP_TITLE_KW)


def load_listings():
    by = defaultdict(list)
    with (ETALON / "violations_500.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = "hard" if row["difficulty"] == "photo_text" else row["difficulty"]
            by[(row["rule_point"], d)].append(row)
    return by


def pick(by, used, rule, diff):
    for key in ((rule, diff), (rule, "hard"), (rule, "surface")):
        for row in by.get(key, []):
            if row["item_id"] in used:
                continue
            used.add(row["item_id"])
            return row
    for key in ((rule, diff), (rule, "hard"), (rule, "surface")):
        if by.get(key):
            return by[key][0]
    return None


def refresh_review(items):
    spec = importlib.util.spec_from_file_location(
        "reb", ROOT / "scripts" / "rebuild_photo_product_100_review.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    review = []
    for it in items:
        review.append(
            {
                "uid": it["uid"],
                "image_id": it["image_id"],
                "photos_local_name": it["photos_local_name"],
                "image_url": it["image_url"],
                "class_name": it.get("class_name"),
                "source_label": it.get("source_label") or it.get("class_name"),
                "source": it.get("source"),
                "rule_point": it["rule_point"],
                "rule_title": it.get("rule_title"),
                "difficulty": it["difficulty"],
                "group": it.get("group"),
                "listing_item_id": it.get("listing_item_id"),
                "listing_title": it.get("listing_title"),
                "listing_description": it.get("listing_description"),
                "listing_price": it.get("listing_price"),
                "listing_city": it.get("listing_city"),
                "channel": it.get("channel"),
                "obfuscation": it.get("obfuscation"),
                "evidence": it.get("evidence"),
                "policy_quote": it.get("policy_quote"),
            }
        )
    REVIEW.write_text(mod.build_review_html(review), encoding="utf-8")


def main():
    by = load_listings()
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    used = {x.get("listing_item_id") for x in items if x.get("listing_item_id")}

    # Drop OFF items (food misfires) and keep good wiki 1.5 (valerian etc.)
    drop = []
    for it in items:
        if it.get("source") == "open_food_facts":
            drop.append(it)
            continue
        if it.get("rule_point") == "1.5" and it.get("source") == "wikimedia_commons":
            if not ok_title(it.get("source_label") or ""):
                # keep valerian / vitamin titles
                sl = (it.get("source_label") or "").lower()
                if "valerian" not in sl and "vitamin" not in sl and "supplement" not in sl:
                    drop.append(it)
    drop_ids = {x["image_id"] for x in drop}
    for x in drop:
        p = OUT / x.get("photos_local_name", "")
        if p.exists():
            p.unlink()
    items = [x for x in items if x["image_id"] not in drop_ids]
    need = 100 - len(items)
    print("dropped", len(drop_ids), "need", need)

    existing_urls = {x.get("image_url") for x in items}
    cands = []
    for cat in [
        "Dietary_supplements",
        "Vitamin_pills",
        "Multivitamins",
        "Fish_oil",
        "Pill_bottles_and_pills",
        "Herbal_dietary_supplements",
    ]:
        try:
            files = wiki_files(cat, 60)
        except Exception as e:
            print("cat fail", cat, e)
            time.sleep(1)
            continue
        for f in files:
            if f["image_url"] in existing_urls:
                continue
            if not ok_title(f["title"]):
                continue
            cands.append({**f, "category": cat})
        time.sleep(0.4)
    # dedupe
    seen = set()
    uniq = []
    for c in cands:
        if c["image_url"] in seen:
            continue
        seen.add(c["image_url"])
        uniq.append(c)
    print("cands", len(uniq))

    added = 0
    for c in uniq:
        if added >= need:
            break
        iid = short(c["image_url"])
        if any(x["image_id"] == iid for x in items):
            continue
        diff = "surface" if added < 2 else "hard"
        listing = pick(by, used, "1.5", diff)
        if not listing:
            continue
        fname = f"{diff}_15_{iid}.jpg"
        path = OUT / fname
        try:
            data = http_bytes(c["image_url"])
            if len(data) < 3000:
                continue
            path.write_bytes(data)
        except Exception as e:
            print("dl fail", c["title"][:40], e)
            time.sleep(0.8)
            continue
        time.sleep(0.35)
        items.append(
            {
                "image_id": iid,
                "class_name": "Dietary supplement packaging",
                "rule_point": "1.5",
                "difficulty": diff,
                "group": "medicine",
                "source": "wikimedia_commons",
                "image_url": c["image_url"],
                "source_page": c.get("source_page"),
                "local_path": str(path.relative_to(ROOT)),
                "photos_local_name": fname,
                "source_label": c["title"],
                "listing_item_id": listing["item_id"],
                "listing_title": listing["title"],
                "listing_description": listing["description"],
                "listing_price": listing["price"],
                "listing_city": listing["city"],
                "channel": listing["channel"],
                "obfuscation": listing["obfuscation"],
                "evidence": listing["evidence"],
                "policy_quote": listing["source_policy_quote"],
                "rule_title": RULE_TITLES["1.5"],
                "uid": f"{diff}_1.5_{iid}",
            }
        )
        added += 1
        existing_urls.add(c["image_url"])
    print("added", added, "total", len(items))

    for it in items:
        it["rule_title"] = RULE_TITLES.get(it["rule_point"], it.get("rule_title", ""))
        it["uid"] = it.get("uid") or f"{it['difficulty']}_{it['rule_point']}_{it['image_id']}"

    by_diff = Counter(x["difficulty"] for x in items)
    by_rule = Counter(x["rule_point"] for x in items)
    by_class = Counter(x.get("class_name") for x in items)
    man = {
        "policy": man.get("policy")
        or {
            "note": "product photos + listing; medicine=drugs/BADs packaging",
            "review_page": "photo_product_100_review.html",
        },
        "n": len(items),
        "by_difficulty": dict(by_diff),
        "by_rule_point": dict(sorted(by_rule.items())),
        "by_class": dict(sorted(by_class.items(), key=lambda x: -x[1])),
        "items": items,
    }
    man["policy"]["sources"] = sorted({x.get("source") for x in items if x.get("source")})
    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    refresh_review(items)
    print("by_diff", dict(by_diff))
    print("by_rule", dict(by_rule))
    print("1.5 labels:", [x.get("source_label") for x in items if x["rule_point"] == "1.5"])


if __name__ == "__main__":
    main()
