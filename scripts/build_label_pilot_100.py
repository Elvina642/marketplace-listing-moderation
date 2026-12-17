"""Пул 100 объектов для согласия двух LLM по label_spec_v1."""
from __future__ import annotations

import json
import random
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data/etalon_violations_500/label_pilot_100"
PHOTOS = ROOT / "data/etalon_violations_500/photos_local"
ETALON = ROOT / "data/etalon_violations_500/violations_500.csv"
OK_CSV = ROOT / "data/etalon_violations_500/photo_ok_pilot_200.csv"
MANIFEST = ROOT / "data/etalon_violations_500/photo_violations_urls.json"
SEED = 42


def _row(
    *,
    item_id: str,
    y_true: int,
    label_status: str,
    difficulty: str,
    modality: str,
    title: str,
    description: str,
    price,
    rule_point: str = "",
    channel: str = "",
    obfuscation: str = "",
    evidence: str = "",
    image_path: str = "",
    source: str = "",
) -> dict:
    return {
        "item_id": item_id,
        "y_true": y_true,
        "label_status": label_status,
        "difficulty": difficulty,
        "modality": modality,
        "title": title or "",
        "description": description or "",
        "price": "" if price is None or (isinstance(price, float) and pd.isna(price)) else price,
        "rule_point": rule_point or "",
        "channel": channel or "",
        "obfuscation": obfuscation or "",
        "evidence": evidence or "",
        "image_path": image_path or "",
        "source": source,
    }


def main() -> None:
    rng = random.Random(SEED)
    et = pd.read_csv(ETALON)
    ok = pd.read_csv(OK_CSV)
    markup = json.loads(MANIFEST.read_text(encoding="utf-8"))["items"]
    markup_files = []
    for m in markup:
        name = m.get("photos_local_name") or f"markup_{m['asin'].strip().rstrip('/')}.png"
        p = PHOTOS / name
        if p.exists():
            markup_files.append(
                {
                    "path": str(p.relative_to(ROOT)).replace("\\", "/"),
                    "item_id": m["item_id"],
                    "asin": m["asin"].strip().rstrip("/"),
                    "item_type": m.get("item_type", ""),
                }
            )
    rng.shuffle(markup_files)

    ok_files = []
    for _, r in ok.iterrows():
        p = PHOTOS / f"ok_{int(r['item_id'])}.jpg"
        if p.exists():
            ok_files.append(
                {
                    "path": str(p.relative_to(ROOT)).replace("\\", "/"),
                    "item_id": int(r["item_id"]),
                    "title": r.get("title") or "Товар",
                    "category_id": r.get("category_id"),
                }
            )
    rng.shuffle(ok_files)

    surface = et[et["difficulty"] == "surface"].sample(n=min(80, len(et[et.difficulty == "surface"])), random_state=SEED)
    hard = et[et["difficulty"] == "hard"].sample(n=min(120, len(et[et.difficulty == "hard"])), random_state=SEED)
    photo_text = et[et["difficulty"] == "photo_text"].sample(
        n=min(40, len(et[et.difficulty == "photo_text"])), random_state=SEED
    )

    surface_l = surface.to_dict("records")
    hard_l = hard.to_dict("records")
    pt_l = photo_text.to_dict("records")
    rng.shuffle(surface_l)
    rng.shuffle(hard_l)
    rng.shuffle(pt_l)

    rows: list[dict] = []
    mi = oi = si = hi = pi = 0

    def take_surface():
        nonlocal si
        r = surface_l[si % len(surface_l)]
        si += 1
        return r

    def take_hard():
        nonlocal hi
        r = hard_l[hi % len(hard_l)]
        hi += 1
        return r

    def take_pt():
        nonlocal pi
        r = pt_l[pi % len(pt_l)]
        pi += 1
        return r

    def take_markup():
        nonlocal mi
        r = markup_files[mi % len(markup_files)]
        mi += 1
        return r

    def take_ok():
        nonlocal oi
        r = ok_files[oi % len(ok_files)]
        oi += 1
        return r

    # violations: 70 = surface 21 + hard 49; modalities text/photo/both
    plan_viol = (
        [("surface", "text")] * 9
        + [("hard", "text")] * 21
        + [("surface", "photo")] * 6
        + [("hard", "photo")] * 14
        + [("surface", "both")] * 6
        + [("hard", "both")] * 14
    )
    assert len(plan_viol) == 70

    for i, (diff, mod) in enumerate(plan_viol):
        if mod == "text":
            src = take_surface() if diff == "surface" else take_hard()
            rows.append(
                _row(
                    item_id=f"pilot_{i:03d}_{src['item_id']}",
                    y_true=1,
                    label_status="violation",
                    difficulty=diff,
                    modality="text",
                    title=src["title"],
                    description=src["description"],
                    price=src.get("price"),
                    rule_point=src.get("rule_point", ""),
                    channel=src.get("channel", "description"),
                    obfuscation=src.get("obfuscation", "none"),
                    evidence=src.get("evidence", ""),
                    image_path="",
                    source="etalon_text",
                )
            )
        elif mod == "photo":
            src = take_pt()
            img = take_markup()
            rows.append(
                _row(
                    item_id=f"pilot_{i:03d}_{img['item_id']}",
                    y_true=1,
                    label_status="violation",
                    difficulty=diff,
                    modality="photo",
                    title=src["title"],
                    description=src["description"],
                    price=src.get("price"),
                    rule_point=src.get("rule_point", ""),
                    channel="image",
                    obfuscation="PHOTO",
                    evidence=src.get("evidence", ""),
                    image_path=img["path"],
                    source="etalon_photo_text+markup",
                )
            )
        else:
            src = take_pt()
            img = take_markup()
            rows.append(
                _row(
                    item_id=f"pilot_{i:03d}_{src['item_id']}_{img['asin']}",
                    y_true=1,
                    label_status="violation",
                    difficulty=diff,
                    modality="both",
                    title=src["title"],
                    description=str(src["description"]) + " " + str(src.get("evidence", "")),
                    price=src.get("price"),
                    rule_point=src.get("rule_point", ""),
                    channel="image|description",
                    obfuscation=src.get("obfuscation", "PHOTO"),
                    evidence=src.get("evidence", ""),
                    image_path=img["path"],
                    source="etalon_photo_text+markup",
                )
            )

    # ok: 30 = text 10 + photo 10 + both 10
    for j in range(10):
        o = take_ok()
        rows.append(
            _row(
                item_id=f"pilot_ok_text_{o['item_id']}",
                y_true=0,
                label_status="ok",
                difficulty="ok",
                modality="text",
                title=o["title"],
                description="Состояние хорошее. Торг уместен.",
                price=1000 + j * 50,
                channel="",
                obfuscation="none",
                evidence="",
                image_path="",
                source="ok_pilot_text",
            )
        )
    for j in range(10):
        o = take_ok()
        rows.append(
            _row(
                item_id=f"pilot_ok_photo_{o['item_id']}",
                y_true=0,
                label_status="ok",
                difficulty="ok",
                modality="photo",
                title="Товар",
                description="Без подробностей в тексте.",
                price=500 + j * 40,
                channel="image",
                obfuscation="none",
                evidence="",
                image_path=o["path"],
                source="ok_pilot_photo",
            )
        )
    for j in range(10):
        o = take_ok()
        rows.append(
            _row(
                item_id=f"pilot_ok_both_{o['item_id']}",
                y_true=0,
                label_status="ok",
                difficulty="ok",
                modality="both",
                title=o["title"],
                description="Продаю. Состояние соответствует фото.",
                price=2000 + j * 100,
                channel="image|description",
                obfuscation="none",
                evidence="",
                image_path=o["path"],
                source="ok_pilot_both",
            )
        )

    assert len(rows) == 100
    rng.shuffle(rows)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "pilot_100.csv", index=False, encoding="utf-8-sig")
    (OUT_DIR / "pilot_100.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    viol = df[df.y_true == 1]
    meta = {
        "n": 100,
        "seed": SEED,
        "by_y_true": df["y_true"].value_counts().to_dict(),
        "by_modality": df["modality"].value_counts().to_dict(),
        "by_difficulty_all": df["difficulty"].value_counts().to_dict(),
        "viol_surface": int((viol.difficulty == "surface").sum()),
        "viol_hard": int((viol.difficulty == "hard").sum()),
        "viol_surface_share": float((viol.difficulty == "surface").mean()),
        "spec": "docs/label_spec_v1.md",
    }
    (OUT_DIR / "pilot_100_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
