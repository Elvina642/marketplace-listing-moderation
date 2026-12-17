"""Add more BAD (1.5) product photos from Open Food Facts; refresh review HTML."""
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
    "1.4": "Препараты инъекционной косметологии / филлеры",
    "1.5": "Биологически активные добавки (БАД)",
    "2.1": "Никотинсодержащая продукция",
    "2.2": "Вейпы / устройства для никотина",
    "2.5": "Алкоголь / спиртосодержащее",
    "4.1": "Взрывчатка / боевое вооружение",
    "4.2": "Оружие (в т.ч. охолощенное / сувенирное)",
    "4.5": "Средства самообороны",
    "4.6": "Ножи-бабочки / скрытого ношения / автоматические",
}


def http_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
        return r.read()


def short(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:16]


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


def off_cands():
    out, seen = [], set()
    for term in ["vitamin C", "multivitamin", "dietary supplement", "omega 3", "fish oil"]:
        q = urllib.parse.urlencode(
            {
                "search_terms": term,
                "search_simple": "1",
                "action": "process",
                "json": "1",
                "page_size": "25",
                "fields": "code,product_name,image_front_url,categories_tags",
            }
        )
        try:
            data = json.loads(http_bytes("https://world.openfoodfacts.org/cgi/search.pl?" + q))
        except Exception as e:
            print("off err", term, e)
            continue
        for p in data.get("products") or []:
            url = p.get("image_front_url")
            if not url or url in seen:
                continue
            seen.add(url)
            out.append(p)
        time.sleep(0.25)
    return out


def main():
    by = load_listings()
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    used = {x.get("listing_item_id") for x in items if x.get("listing_item_id")}

    hard_bottles = [x for x in items if x.get("class_name") == "Bottle" and x.get("difficulty") == "hard"]
    drop = {x["image_id"] for x in hard_bottles[:6]}
    for x in items:
        if x["image_id"] in drop:
            p = OUT / x.get("photos_local_name", "")
            if p.exists():
                p.unlink()
    items = [x for x in items if x["image_id"] not in drop]
    need = 100 - len(items)
    print("need", need)

    cands = off_cands()
    print("off cands", len(cands))
    added = 0
    for p in cands:
        if added >= need:
            break
        url = p["image_front_url"]
        iid = short(url)
        if any(x["image_id"] == iid for x in items):
            continue
        diff = "surface" if added < 2 else "hard"
        listing = pick(by, used, "1.5", diff)
        if not listing:
            continue
        fname = f"{diff}_15_{iid}.jpg"
        path = OUT / fname
        try:
            data = http_bytes(url)
            if len(data) < 3000:
                continue
            path.write_bytes(data)
        except Exception as e:
            print("dl fail", e)
            continue
        time.sleep(0.2)
        items.append(
            {
                "image_id": iid,
                "class_name": "Dietary supplement packaging",
                "rule_point": "1.5",
                "difficulty": diff,
                "group": "medicine",
                "source": "open_food_facts",
                "image_url": url,
                "source_page": f"https://world.openfoodfacts.org/product/{p.get('code')}",
                "local_path": str(path.relative_to(ROOT)),
                "photos_local_name": fname,
                "source_label": p.get("product_name"),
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
    print("added BAD", added, "total", len(items))

    for it in items:
        if not it.get("listing_title"):
            listing = pick(by, used, it["rule_point"], it["difficulty"])
            if listing:
                it.update(
                    {
                        "listing_item_id": listing["item_id"],
                        "listing_title": listing["title"],
                        "listing_description": listing["description"],
                        "listing_price": listing["price"],
                        "listing_city": listing["city"],
                        "channel": listing["channel"],
                        "obfuscation": listing["obfuscation"],
                        "evidence": listing["evidence"],
                        "policy_quote": listing["source_policy_quote"],
                    }
                )
        it["rule_title"] = RULE_TITLES.get(it["rule_point"], "")
        it["uid"] = it.get("uid") or f"{it['difficulty']}_{it['rule_point']}_{it['image_id']}"

    by_diff = Counter(x["difficulty"] for x in items)
    by_rule = Counter(x["rule_point"] for x in items)
    by_class = Counter(x.get("class_name") for x in items)
    man = {
        "policy": {
            "note": "product photos + listing text for accept/reject; medicine = drugs/BADs packaging not lab equipment",
            "split_target": {"surface": 30, "hard": 70},
            "review_page": "photo_product_100_review.html",
            "rejected_sources": [
                "amazon_markup_screenshots",
                "hunt_ai_ui_screenshots",
                "medical_equipment_lab",
            ],
            "sources": sorted({x.get("source") for x in items if x.get("source")}),
        },
        "n": len(items),
        "by_difficulty": dict(by_diff),
        "by_rule_point": dict(sorted(by_rule.items())),
        "by_class": dict(sorted(by_class.items(), key=lambda x: -x[1])),
        "items": items,
    }
    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")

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
    print("by_diff", dict(by_diff))
    print("by_rule", dict(by_rule))
    print("medicine", by_rule.get("1.2", 0) + by_rule.get("1.5", 0))
    print("wrote", REVIEW)


if __name__ == "__main__":
    main()
