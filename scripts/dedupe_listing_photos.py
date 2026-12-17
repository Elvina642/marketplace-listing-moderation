"""Make every listing photo unique by content hash; replace duplicates."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import ssl
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"
OUT_HARD = ETALON / "photos_hard_covers"
OUT_SURF = ETALON / "photos_surface_filled"
CLASSES = ROOT / "data" / "raw" / "open_images_meta" / "classes.csv"
BBOX = ROOT / "data" / "raw" / "open_images_meta" / "val_bbox.csv"
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (compatible; course-moderation-etalon/1.6)"

# Extra Pexels IDs by cover kind (many unique)
PEXELS_IDS = {
    "cream": [6690236, 5911997, 19644201, 3685530, 3762879, 3738340, 3738339, 4041391, 3738347, 6621462],
    "vitamin": [3683074, 3683041, 208512, 3683107, 3683098, 40568, 139398, 761546, 3683047, 2280549],
    "phone_case": [788946, 607812, 1092644, 47261, 699122, 404280, 1038628, 341523],
    "charger": [4219861, 5082579, 163117, 5082567, 4219654, 5082568],
    "keychain": [1145434, 279810, 40192, 40191, 220237],
    "balloon": [1647900, 266667, 1684187, 158935, 1190298, 796606],
    "perfume": [965989, 258244, 965990, 1961795, 965987],
    "outlet": [257736, 5691622, 257736, 1112598],
    "souvenir": [1001914, 163036, 1001915, 1049626, 35619],
    "earbuds": [3780681, 3394665, 373945, 3394651, 3780683],
    "sanitizer": [3987141, 4041392, 3986989, 3987140],
    "whipped_cream": [1126359, 1126358, 1126357],
    "box_oil": [33783, 725992, 33784, 1435904],
    "bottle_decor": [],
    "knife_tour": [],
    "pack": [],
}

OI_KIND = {
    "bottle_decor": ["Bottle", "Wine", "Beer"],
    "sanitizer": ["Bottle"],
    "knife_tour": ["Knife", "Dagger"],
    "phone_case": ["Mobile phone"],
    "earbuds": ["Headphones"],
    "perfume": ["Perfume", "Cosmetics", "Lipstick"],
    "charger": ["Mobile phone"],
    "outlet": ["Light switch"],
    "souvenir": ["Toy", "Sculpture"],
    "box_oil": ["Bottle"],
    "balloon": ["Balloon"],
    "whipped_cream": ["Bottle"],
    "cream": ["Cosmetics", "Perfume"],
    "vitamin": ["Bottle"],
    "pack": ["Bottle"],
    "keychain": ["Mobile phone"],
    None: ["Bottle", "Knife", "Mobile phone", "Headphones", "Perfume", "Toy", "Balloon"],
}


def sha(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def download(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
            data = r.read()
    except Exception as e:
        print("  fail", url[:65], e)
        return None
    if len(data) < 3000:
        return None
    return data


def pexels_url(pid: int) -> str:
    return f"https://images.pexels.com/photos/{pid}/pexels-photo-{pid}.jpeg?auto=compress&cs=tinysrgb&w=800"


def load_oi() -> dict[str, list[str]]:
    name_to_id = {
        r["DisplayName"]: r["LabelName"]
        for r in csv.DictReader(CLASSES.open(encoding="utf-8"))
    }
    want = set()
    for names in OI_KIND.values():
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
            if area < 0.08:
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


def cover_kind(it: dict) -> str | None:
    return it.get("cover_kind") or None


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    oi = load_oi()
    oi_cursor = defaultdict(int)
    pex_cursor = defaultdict(int)

    # Map slot -> bytes currently
    used_hashes: set[str] = set()
    keep_first: dict[str, int] = {}  # hash -> first slot
    dups: list[dict] = []

    for it in sorted(man["items"], key=lambda x: x["slot"]):
        rel = (it.get("image_url") or "").replace("\\", "/")
        if not rel:
            dups.append(it)
            continue
        path = ETALON / rel
        if not path.exists():
            dups.append(it)
            continue
        data = path.read_bytes()
        h = sha(data)
        if h in used_hashes:
            dups.append(it)
        else:
            used_hashes.add(h)
            keep_first[h] = it["slot"]

    print("unique kept", len(used_hashes), "to replace", len(dups))

    replaced = 0
    for it in dups:
        kind = cover_kind(it)
        data = None
        remote = None
        note = None

        # try pexels unique
        ids = list(PEXELS_IDS.get(kind or "", [])) + [
            1028736,
            159644,
            3738345,
            4041393,
            4202325,
            5632397,
            5632400,
            6621464,
            4041394,
            3780685,
            3394650,
            1684149,
            1190297,
            220237,
            40193,
            965991,
            1435904,
            725991,
            1049625,
            35620,
        ]
        for _ in range(len(ids)):
            pid = ids[pex_cursor[kind] % len(ids)]
            pex_cursor[kind] += 1
            url = pexels_url(pid)
            blob = download(url)
            if not blob:
                continue
            h = sha(blob)
            if h in used_hashes:
                continue
            data, remote, note = blob, url.split("?")[0], f"pexels:{pid}"
            break

        # OI unique
        if not data:
            classes = OI_KIND.get(kind) or OI_KIND[None]
            for cname in classes:
                pool = oi.get(cname, [])
                while oi_cursor[cname] < len(pool):
                    iid = pool[oi_cursor[cname]]
                    oi_cursor[cname] += 1
                    url = f"https://open-images-dataset.s3.amazonaws.com/validation/{iid}.jpg"
                    blob = download(url)
                    if not blob:
                        continue
                    h = sha(blob)
                    if h in used_hashes:
                        continue
                    data, remote, note = blob, url, f"oi:{cname}:{iid}"
                    break
                if data:
                    break

        if not data:
            print("FAIL unique", it["slot"], kind, it.get("title"))
            continue

        h = sha(data)
        used_hashes.add(h)
        diff = it["difficulty"]
        rp = it["rule_point"].replace(".", "")
        folder = OUT_HARD if diff == "hard" else OUT_SURF
        folder.mkdir(parents=True, exist_ok=True)
        # remove old file if exclusive
        old = (it.get("image_url") or "").replace("\\", "/")
        local_name = f"{diff}_{rp}_{it['slot']:03d}_u.jpg"
        path = folder / local_name
        path.write_bytes(data)
        # cleanup old path if under our dirs and not used elsewhere
        it["image_url"] = f"{folder.name}/{local_name}"
        it["image_url_remote"] = remote or ""
        it["photo_source"] = note
        if old:
            op = ETALON / old
            still = any(
                (x.get("image_url") or "").replace("\\", "/") == old
                for x in man["items"]
                if x["slot"] != it["slot"]
            )
            if op.exists() and not still and op != path:
                try:
                    op.unlink()
                except OSError:
                    pass
        replaced += 1
        print("OK", it["slot"], note)

    # final verify
    hashes = []
    for it in man["items"]:
        rel = (it.get("image_url") or "").replace("\\", "/")
        p = ETALON / rel
        hashes.append(sha(p.read_bytes()))
    assert len(hashes) == len(set(hashes)), (
        f"still dups {len(hashes)-len(set(hashes))}"
    )

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(man["items"]), encoding="utf-8")
    print("replaced", replaced, "unique", len(set(hashes)), "/100")


if __name__ == "__main__":
    main()
