"""Cull non-listing scenes (surgery, soldiers/military) and bad BAD misfires; refresh review."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import re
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

# Filename / label heuristics for scenes we never want as listing product photos
SCENE_BAD_RE = re.compile(
    r"("
    r"soldier|military|army|camouflage|camo|uniform|troops|infantry|"
    r"battlefield|combat|war\b|marines|navy seal|"
    r"surgery|surgical|operation|operating.?room|hospital.?bed|"
    r"patient|doctor|nurse|clinic|lab\b|laboratory|microscope|"
    r"injection.?site|blood.?draw|iv.?drip|stethoscope|"
    r"pig food|fact vs\.? fiction|bodybuilding supplements in store|"
    r"shelf|supermarket|grocery store"
    r")",
    re.I,
)

# OI class / rule pairs that are often documentary scenes rather than product shots
SCENE_PRONE_CLASSES = {
    "Weapon",  # often people holding guns / soldiers
    "Rifle",
    "Shotgun",
    "Cannon",
    "Missile",
    "Medical equipment",
}

# Curated Wikimedia product packaging for medicine / BAD replacements
WIKI_MED_FILES = [
    "File:Pill Bottle Spilled.jpg",
    "File:Bottle of Assorted Pills.JPG",
    "File:Pill Bottle of Assorted Pills.JPG",
    "File:Capsules Spilling from Bottle (34356373370).jpg",
    "File:A bottle of Valerian capsules.jpg",
    "File:B vitamin supplement tablets.jpg",
    "File:500 mg calcium supplements with vitamin D.jpg",
    "File:Contents omega369.jpg",
    "File:Advilliquidgels.jpg",
    "File:Amlodipin Sandoz bottle.jpg",
    "File:Fish oil capsules.jpg",
    "File:Cod liver oil capsules.jpg",
    "File:Melatonin softgels.jpg",
    "File:Vitamin C tablets.jpg",
    "File:Multivitamin tablets.jpg",
    "File:Spirulina tablets.jpg",
    "File:Glucosamine chondroitin.jpg",
    "File:Ibuprofen 200 mg tablets.jpg",
]

# Product-like knife / handgun / bottle replacements from OI if needed — filled at runtime from kept pool plan
OI_SAFE_SURFACE_CLASSES = {"Handgun", "Knife", "Dagger", "Wine", "Beer", "Bottle"}


def http_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return r.read()


def http_json(url: str) -> dict:
    return json.loads(http_bytes(url))


def short(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:16]


def wiki_file(title: str) -> dict | None:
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
    data = http_json(f"https://commons.wikimedia.org/w/api.php?{q}")
    for p in (data.get("query") or {}).get("pages", {}).values():
        if "imageinfo" not in p:
            return None
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"):
            return None
        url = (ii.get("thumburl") or ii.get("url") or "").split("?")[0]
        name = p.get("title", "").replace("File:", "")
        return {
            "title": name,
            "image_url": url,
            "source_page": "https://commons.wikimedia.org/wiki/"
            + urllib.parse.quote(p.get("title", "")),
        }
    return None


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


def is_scene_item(it: dict) -> bool:
    blob = " ".join(
        str(it.get(k) or "")
        for k in ("source_label", "class_name", "photos_local_name", "image_id")
    )
    if SCENE_BAD_RE.search(blob):
        return True
    # Explicit bad BAD labels we already know
    sl = (it.get("source_label") or "").lower()
    if any(
        x in sl
        for x in (
            "pig food",
            "fact vs",
            "bodybuilding supplements in store",
            "soldier",
            "military",
            "surgery",
            "operating",
        )
    ):
        return True
    # Documentary weapon/missile/cannon often not product shots
    if it.get("class_name") in {"Cannon", "Missile"}:
        return True
    return False


def attach_listing(it, by, used):
    if it.get("listing_title"):
        it["rule_title"] = RULE_TITLES.get(it["rule_point"], it.get("rule_title", ""))
        it["uid"] = it.get("uid") or f"{it['difficulty']}_{it['rule_point']}_{it['image_id']}"
        return
    listing = pick(by, used, it["rule_point"], it["difficulty"])
    if not listing:
        listing = {
            "item_id": "",
            "title": f"[нет карточки] {it['rule_point']}",
            "description": RULE_TITLES.get(it["rule_point"], ""),
            "price": "",
            "city": "",
            "channel": "image",
            "obfuscation": "PHOTO" if it["difficulty"] == "hard" else "none",
            "evidence": "",
            "source_policy_quote": RULE_TITLES.get(it["rule_point"], ""),
        }
    it.update(
        {
            "listing_item_id": listing.get("item_id", ""),
            "listing_title": listing.get("title", ""),
            "listing_description": listing.get("description", ""),
            "listing_price": listing.get("price", ""),
            "listing_city": listing.get("city", ""),
            "channel": listing.get("channel", "image"),
            "obfuscation": listing.get("obfuscation", "none"),
            "evidence": listing.get("evidence", ""),
            "policy_quote": listing.get("source_policy_quote", ""),
            "rule_title": RULE_TITLES.get(it["rule_point"], ""),
            "uid": f"{it['difficulty']}_{it['rule_point']}_{it['image_id']}",
        }
    )


def make_med_item(meta, rule, diff, listing, root=ROOT):
    iid = short(meta["image_url"])
    fname = f"{diff}_{rule.replace('.', '')}_{iid}.jpg"
    path = OUT / fname
    data = http_bytes(meta["image_url"])
    if len(data) < 3000:
        raise ValueError("too small")
    path.write_bytes(data)
    return {
        "image_id": iid,
        "class_name": "Medication packaging" if rule == "1.2" else "Dietary supplement packaging",
        "rule_point": rule,
        "difficulty": diff,
        "group": "medicine",
        "source": "wikimedia_commons",
        "image_url": meta["image_url"],
        "source_page": meta.get("source_page"),
        "local_path": str(path.relative_to(root)),
        "photos_local_name": fname,
        "source_label": meta["title"],
        "listing_item_id": listing["item_id"],
        "listing_title": listing["title"],
        "listing_description": listing["description"],
        "listing_price": listing["price"],
        "listing_city": listing["city"],
        "channel": listing["channel"],
        "obfuscation": listing["obfuscation"],
        "evidence": listing["evidence"],
        "policy_quote": listing["source_policy_quote"],
        "rule_title": RULE_TITLES[rule],
        "uid": f"{diff}_{rule}_{iid}",
    }


def oi_candidates(needed_rules: list[tuple[str, str, str]], exclude_ids: set[str]) -> list[dict]:
    """Pull extra product-like OI ids from local val bbox for Knife/Handgun/Wine/Beer."""
    classes_path = ROOT / "data" / "raw" / "open_images_meta" / "classes.csv"
    bbox_path = ROOT / "data" / "raw" / "open_images_meta" / "val_bbox.csv"
    if not classes_path.exists() or not bbox_path.exists():
        return []
    name_to_id = {}
    with classes_path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name_to_id[row["DisplayName"]] = row["LabelName"]
    want_names = {
        "Handgun": ("4.2", "weapons"),
        "Knife": ("4.6", "weapons"),
        "Dagger": ("4.6", "weapons"),
        "Wine": ("2.5", "nicotine_alcohol"),
        "Beer": ("2.5", "nicotine_alcohol"),
    }
    label_map = {name_to_id[n]: (n, *want_names[n]) for n in want_names if n in name_to_id}
    buckets = defaultdict(list)
    with bbox_path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            lid = row.get("LabelName") or row.get("LabelName".lower())
            # Open Images CSV columns: ImageID,Source,LabelName,Confidence,XMin,...
            if "LabelName" not in row:
                continue
            if row["LabelName"] not in label_map:
                continue
            iid = row["ImageID"]
            if iid in exclude_ids:
                continue
            # Prefer large boxes (product-like closeups): area
            try:
                area = (float(row["XMax"]) - float(row["XMin"])) * (
                    float(row["YMax"]) - float(row["YMin"])
                )
            except Exception:
                area = 0
            if area < 0.08:
                continue
            cname, rule, group = label_map[row["LabelName"]]
            buckets[cname].append((area, iid, cname, rule, group))
    out = []
    for cname, rows in buckets.items():
        rows.sort(reverse=True)
        for area, iid, cn, rule, group in rows[:40]:
            out.append(
                {
                    "image_id": iid,
                    "class_name": cn,
                    "rule_point": rule,
                    "group": group,
                    "image_url": f"https://open-images-dataset.s3.amazonaws.com/validation/{iid}.jpg",
                    "source": "open_images_val",
                    "area": area,
                }
            )
    return out


def refresh_review(items):
    spec = importlib.util.spec_from_file_location(
        "reb", ROOT / "scripts" / "rebuild_photo_product_100_review.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    keys = [
        "uid",
        "image_id",
        "photos_local_name",
        "image_url",
        "class_name",
        "source_label",
        "source",
        "rule_point",
        "rule_title",
        "difficulty",
        "group",
        "listing_item_id",
        "listing_title",
        "listing_description",
        "listing_price",
        "listing_city",
        "channel",
        "obfuscation",
        "evidence",
        "policy_quote",
    ]
    review = [{k: it.get(k) for k in keys} for it in items]
    REVIEW.write_text(mod.build_review_html(review), encoding="utf-8")


def main():
    by = load_listings()
    man = json.loads(MAN.read_text(encoding="utf-8"))
    items = man["items"]
    used = {x.get("listing_item_id") for x in items if x.get("listing_item_id")}

    # Also cull Weapon/Rifle/Shotgun that are likely scenes: keep Handgun/Knife/Dagger preferentially.
    # User: no soldiers in uniform. OI "Weapon"/"Rifle"/"Shotgun" often military — drop them all for now
    # and refill with Handgun/Knife product-like + med packaging.
    force_drop_classes = {"Weapon", "Rifle", "Shotgun", "Cannon", "Missile", "Medical equipment"}

    dropped = []
    kept = []
    for it in items:
        reason = None
        if is_scene_item(it):
            reason = "scene_heuristic"
        elif it.get("class_name") in force_drop_classes:
            reason = f"class:{it.get('class_name')}"
        if reason:
            dropped.append((reason, it))
            p = OUT / it.get("photos_local_name", "")
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        else:
            kept.append(it)

    print("dropped", len(dropped), "kept", len(kept))
    for reason, it in dropped[:25]:
        print(" -", reason, it.get("class_name"), it.get("source_label") or it.get("image_id"))

    exclude_ids = {x["image_id"] for x in kept} | {x[1]["image_id"] for x in dropped}
    need = 100 - len(kept)
    print("need replacements", need)

    # 1) Medicine / BAD packaging from Wikimedia
    existing_labels = {(x.get("source_label") or "") for x in kept}
    existing_urls = {x.get("image_url") for x in kept}
    wiki_ok = []
    for title in WIKI_MED_FILES:
        try:
            meta = wiki_file(title)
        except Exception as e:
            print("wiki fail", title, e)
            time.sleep(0.5)
            continue
        time.sleep(0.25)
        if not meta:
            print("missing", title)
            continue
        if meta["title"] in existing_labels or meta["image_url"] in existing_urls:
            continue
        if SCENE_BAD_RE.search(meta["title"]):
            continue
        wiki_ok.append(meta)

    added = []
    # Prefer fill medicine slots: ~1/3 of replacements as 1.2/1.5, rest weapons/alcohol product shots
    med_quota = max(6, need // 3)
    for i, meta in enumerate(wiki_ok):
        if len(added) >= med_quota or len(kept) + len(added) >= 100:
            break
        # alternate 1.2 / 1.5; surface first few
        rule = "1.5" if ("vitamin" in meta["title"].lower() or "supplement" in meta["title"].lower() or "omega" in meta["title"].lower() or "valerian" in meta["title"].lower() or "fish oil" in meta["title"].lower() or "melatonin" in meta["title"].lower() or "spirulina" in meta["title"].lower() or "glucosamine" in meta["title"].lower()) else "1.2"
        # Advil etc are OTC meds -> 1.2
        if any(k in meta["title"].lower() for k in ("advil", "ibuprofen", "amlodipin", "pill bottle", "assorted pills", "capsules spilling")):
            rule = "1.2" if "supplement" not in meta["title"].lower() else "1.5"
        diff = "surface" if sum(1 for x in kept + added if x["difficulty"] == "surface") < 30 else "hard"
        listing = pick(by, used, rule, diff)
        if not listing:
            continue
        try:
            it = make_med_item(meta, rule, diff, listing)
        except Exception as e:
            print("dl med fail", meta["title"], e)
            time.sleep(0.6)
            continue
        time.sleep(0.3)
        added.append(it)
        existing_urls.add(meta["image_url"])
        existing_labels.add(meta["title"])

    print("added med", len(added))

    # 2) OI Handgun/Knife/Wine/Beer closeups
    still = 100 - (len(kept) + len(added))
    if still > 0:
        oi = oi_candidates([], exclude_ids | {x["image_id"] for x in added})
        # prefer Handgun / Knife / Dagger first
        order = {"Handgun": 0, "Knife": 1, "Dagger": 2, "Wine": 3, "Beer": 4}
        oi.sort(key=lambda x: (order.get(x["class_name"], 9), -x.get("area", 0)))
        for cand in oi:
            if still <= 0:
                break
            if cand["image_id"] in exclude_ids or any(
                x["image_id"] == cand["image_id"] for x in kept + added
            ):
                continue
            surf_n = sum(1 for x in kept + added if x["difficulty"] == "surface")
            diff = "surface" if surf_n < 30 else "hard"
            listing = pick(by, used, cand["rule_point"], diff)
            if not listing:
                continue
            fname = f"{diff}_{cand['rule_point'].replace('.', '')}_{cand['image_id']}.jpg"
            path = OUT / fname
            try:
                data = http_bytes(cand["image_url"])
                if len(data) < 3000:
                    continue
                path.write_bytes(data)
            except Exception as e:
                print("oi dl fail", cand["image_id"], e)
                continue
            time.sleep(0.12)
            it = {
                "image_id": cand["image_id"],
                "class_name": cand["class_name"],
                "rule_point": cand["rule_point"],
                "difficulty": diff,
                "group": cand["group"],
                "source": "open_images_val",
                "image_url": cand["image_url"],
                "local_path": str(path.relative_to(ROOT)),
                "photos_local_name": fname,
                "source_label": cand["class_name"],
                "listing_item_id": listing["item_id"],
                "listing_title": listing["title"],
                "listing_description": listing["description"],
                "listing_price": listing["price"],
                "listing_city": listing["city"],
                "channel": listing["channel"],
                "obfuscation": listing["obfuscation"],
                "evidence": listing["evidence"],
                "policy_quote": listing["source_policy_quote"],
                "rule_title": RULE_TITLES.get(cand["rule_point"], ""),
                "uid": f"{diff}_{cand['rule_point']}_{cand['image_id']}",
            }
            added.append(it)
            exclude_ids.add(cand["image_id"])
            still -= 1
        print("after OI still", still, "added total", len(added))

    items = kept + added
    # If still short, duplicate-fill is wrong — report
    if len(items) < 100:
        print("WARNING short pool", len(items))
    items = items[:100]

    for it in items:
        attach_listing(it, by, used)

    by_diff = Counter(x["difficulty"] for x in items)
    by_rule = Counter(x["rule_point"] for x in items)
    by_class = Counter(x.get("class_name") for x in items)
    man_out = {
        "policy": {
            "note": "product listing photos only; NO surgery/lab ops, NO soldiers/military scenes; medicine=packaging 1.2/1.5",
            "split_target": {"surface": 30, "hard": 70},
            "review_page": "photo_product_100_review.html",
            "rejected_scenes": ["surgery/operations", "soldiers/military uniform", "store shelves", "lab equipment"],
            "rejected_sources": [
                "amazon_markup_screenshots",
                "hunt_ai_ui_screenshots",
                "medical_equipment_lab",
            ],
            "sources": sorted({x.get("source") for x in items if x.get("source")}),
            "dropped_n": len(dropped),
        },
        "n": len(items),
        "by_difficulty": dict(by_diff),
        "by_rule_point": dict(sorted(by_rule.items())),
        "by_class": dict(sorted(by_class.items(), key=lambda x: -x[1])),
        "items": items,
    }
    MAN.write_text(json.dumps(man_out, ensure_ascii=False, indent=2), encoding="utf-8")
    refresh_review(items)
    print("final n", len(items))
    print("by_diff", dict(by_diff))
    print("by_rule", dict(by_rule))
    print("by_class top", man_out["by_class"])
    print("medicine", by_rule.get("1.2", 0) + by_rule.get("1.5", 0))
    print("1.5 labels", [x.get("source_label") for x in items if x["rule_point"] == "1.5"])
    print("1.2 labels", [x.get("source_label") for x in items if x["rule_point"] == "1.2"][:12])


if __name__ == "__main__":
    main()
