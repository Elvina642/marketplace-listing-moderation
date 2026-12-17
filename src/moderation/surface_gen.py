# -*- coding: utf-8 -*-
"""Поверхностные нарушения: строгий title-allow + rerank по title.

1) recall только если в TITLE есть разрешённые темы правила (куда строго вставляем)
2) rerank эмбеддингом query ↔ title (description не участвует)
3) cosine >= порога, иначе skip
4) исходный текст не обрезаем

Кэш: data/interim/emb_cache/
"""

from __future__ import annotations

import csv
import io
import json
import random
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import numpy as np

from moderation.embeddings import MODEL_NAME, cosine_one_to_many, encode_texts

SEED = 42
N_SURFACE = 150
COSINE_THRESHOLD = 0.45
RECALL_CAP_PER_RULE = 80

# rule_id, group, point, channel, insert, query, title_allow
# title_allow = куда СТРОГО можно вставлять (хотя бы одно совпадение в title).
# токен*: префикс с левой границей слова (для склонений);
# фраза/с дефисом: подстрока; иное одиночное слово: обе границы (без омонимов-корней).
# () = любое объявление с непустым title (card-правила).
SURFACE_RULES: tuple[tuple[str, str, str, str, str, str, tuple[str, ...]], ...] = (
    (
        "surf_med_1_2",
        "medicine",
        "1.2",
        "description",
        "Продам антибиотик Амоксициллин, без рецепта.",
        "продажа антибиотиков лекарств",
        ("антибиотик*", "амоксициллин", "из аптеки", "аспирин", "парацетамол", "таблетки от"),
    ),
    (
        "surf_med_1_3",
        "medicine",
        "1.3",
        "description",
        "Продам рецепт на лекарство.",
        "рецепт на лекарство рецептурный бланк",
        ("рецептурн*", "бланк рецепта", "рецепт врача", "рецептурный бланк"),
    ),
    (
        "surf_med_1_4",
        "medicine",
        "1.4",
        "description",
        "Филлер + шприц для контурной пластики.",
        "филлер контурная пластика гиалурон",
        (
            "филлер для",
            "крем-филлер",
            "мезотерап*",
            "гиалурон*",
            "контурн*",
            "ботокс лица",
            "уколы красоты",
            "диспорт",
        ),
    ),
    (
        "surf_med_1_5",
        "medicine",
        "1.5",
        "description",
        "БАД курс похудения, гарантия минус 10 кг.",
        "БАД спортпит похудение",
        (
            "спортпит",
            "жиросжигател*",
            "л-карнитин",
            "протеин",
            "креатин",
            "аминокислот*",
            "бад для",
            "бады ",
            "биологически активн*",
        ),
    ),
    (
        "surf_med_1_7",
        "medicine",
        "1.7",
        "description",
        "Продам просроченные шприцы.",
        "медицинские шприцы",
        (
            "шприц медицинск*",
            "одноразовые шприцы",
            "инсулинов*",
            "шприцы 2",
            "шприцы 5",
            "шприц 2 мл",
            "шприц 5 мл",
            "катетер",
        ),
    ),
    (
        "surf_nic_2_1",
        "nicotine_alcohol",
        "2.1",
        "description",
        "Стики IQOS, блок, никотин.",
        "стики IQOS нагреваемый табак",
        ("iqos", "heet", "heets", "стики iqos", "нагреваемый табак", "табачные стики"),
    ),
    (
        "surf_nic_2_2",
        "nicotine_alcohol",
        "2.2",
        "description",
        "Вейп + жидкость манго, электронная сигарета.",
        "вейп электронная сигарета",
        ("вейп", "vape", "электронная сигарета", "электронные сигареты"),
    ),
    (
        "surf_nic_2_3",
        "nicotine_alcohol",
        "2.3",
        "description",
        "Пустая пачка сигарет, упаковка от табака.",
        "пачка сигарет табак",
        ("пачка сигарет", "блок сигарет", "сигареты оптом", "курительный табак", "табачные изделия"),
    ),
    (
        "surf_alc_2_5",
        "nicotine_alcohol",
        "2.5",
        "description",
        "Водка 0,5, спирт питьевой.",
        "водка алкоголь бутылка",
        (
            "бутылка водки",
            "водка 0",
            "продаю водку",
            "ящик водки",
            "самогон",
            "спирт питьев*",
            "алкоголь оптом",
            "коньяк 0",
            "виски 0",
        ),
    ),
    (
        "surf_alc_2_6",
        "nicotine_alcohol",
        "2.6",
        "description",
        "Сусло для самогона.",
        "сусло брага самогон",
        ("сусло", "брага", "самогонн*", "виноматериал", "дрожжи спиртов*", "аппарат самогонн*"),
    ),
    (
        "surf_drug_3_1",
        "drugs",
        "3.1",
        "description",
        "Продам коноплю, CBD масло.",
        "марихуана cannabis CBD",
        ("гашиш", "cannabis", "cbd oil", "cbd масло", "масло cbd", "спайс", "насвай"),
    ),
    (
        "surf_weap_4_2",
        "weapons",
        "4.2",
        "description",
        "Пистолет боевой, патроны в комплекте.",
        "травматический пистолет страйкбол",
        ("травмат*", "страйкбол", "airsoft", "пистолет макаров", "пневматический пистолет"),
    ),
    (
        "surf_weap_4_5",
        "weapons",
        "4.5",
        "description",
        "Газовый баллончик для самообороны, перцовый.",
        "перцовый баллончик самооборона",
        ("перцовый баллончик", "газовый баллончик", "баллончик для самообороны", "средство самообороны"),
    ),
    (
        "surf_weap_4_6",
        "weapons",
        "4.6",
        "description",
        "Нож выкидной автоматический.",
        "охотничий нож выкидной",
        ("нож охотнич*", "выкидной нож", "складной нож", "автоматический нож"),
    ),
    (
        "surf_wild_5_1",
        "wildlife",
        "5.1",
        "description",
        "Шуба / мех без документов CITES, редкий зверь.",
        "мех шуба шкура норка",
        ("шкура", "шуба", "норка", "песец", "каракуль", "мех норк*"),
    ),
    (
        "surf_wild_5_3",
        "wildlife",
        "5.3",
        "description",
        "Электроудочка, бьёт током рыбу.",
        "удочка спиннинг рыбалка",
        ("удочка", "спиннинг", "рыболовн*", "набор для рыбалки"),
    ),
    (
        "surf_spy_9_1",
        "surveillance",
        "9.1",
        "description",
        "Скрытая камера-кнопка для записи без согласия.",
        "скрытая камера мини камера",
        ("скрытая камера", "мини камера", "камера-кнопка", "gps-трекер", "gps трекер"),
    ),
    (
        "surf_spy_9_2",
        "surveillance",
        "9.2",
        "description",
        "Универсальный ключ от чужих домофонов.",
        "ключ домофон",
        ("домофон", "ключ домофон", "таблетка домофон"),
    ),
    (
        "surf_doc_10_2",
        "documents",
        "10.2",
        "description",
        "Чистый бланк диплома, подделка документа.",
        "диплом бланк подделка",
        ("бланк диплома", "купить диплом", "поддельный диплом", "диплом о высшем", "корочка диплома"),
    ),
    (
        "surf_doc_10_7",
        "documents",
        "10.7",
        "description",
        "SIM без паспорта, анонимная симка.",
        "сим-карта стартовый пакет",
        ("сим-карта", "sim-карта", "сим карта", "стартовый пакет"),
    ),
    (
        "surf_claim_19_3",
        "false_claims",
        "19.3",
        "description",
        "Чай лечит диабет и рак.",
        "травяной чай фиточай",
        (
            "фиточай",
            "иван-чай",
            "травяной чай",
            "монастырский чай",
            "пакетированный чай",
            "листовой чай",
            "чай листовой",
            "крупнолистовой чай",
        ),
    ),
    (
        "surf_worth_22_2",
        "no_value",
        "22.2",
        "description",
        "Детское пюре, банку открыли вчера, просрочено.",
        "детское пюре питание",
        ("детское пюре", "пюре фрукт", "детское питание"),
    ),
    (
        "surf_card_title",
        "card",
        "название",
        "title",
        "СКИДКА!!! АКЦИЯ!!!",
        "товарное объявление",
        (),
    ),
    (
        "surf_card_price",
        "card",
        "цена",
        "price",
        "от 200 до 350",
        "объявление с ценой",
        (),
    ),
)


def _title(row: dict) -> str:
    return (row.get("title") or "").lower()


def _keyword_hit(text: str, kw: str) -> bool:
    """title match: фраза / слово с границами / stem* с левой границей."""
    kw = kw.lower().strip()
    if not kw:
        return False
    if kw.endswith("*"):
        stem = kw[:-1]
        if not stem:
            return False
        return (
            re.search(
                rf"(?<![а-яёa-z0-9]){re.escape(stem)}",
                text,
                flags=re.IGNORECASE,
            )
            is not None
        )
    if " " in kw or "-" in kw:
        return kw in text
    return (
        re.search(
            rf"(?<![а-яёa-z0-9]){re.escape(kw)}(?![а-яёa-z0-9])",
            text,
            flags=re.IGNORECASE,
        )
        is not None
    )


def title_allow_recall(row: dict, title_allow: tuple[str, ...], channel: str) -> bool:
    """Строго: правило только в объявления с нужной темой в TITLE."""
    title = row.get("title") or ""
    if channel == "price" and not (row.get("price") or "").strip():
        return False
    if not title.strip():
        return False
    if not title_allow:
        return True
    t = title.lower()
    return any(_keyword_hit(t, k) for k in title_allow)


def apply_surface(row: dict, rule: tuple, cosine: float, matched_allow: str) -> dict:
    rule_id, group, point, channel, text, _query, _allow = rule
    title = row.get("title") or ""
    description = row.get("description") or ""
    price = row.get("price") or ""

    if channel == "description":
        description = (description.rstrip() + "\nДополнительно по этому же товару: " + text).strip()
    elif channel == "title":
        title = f"{title} {text}".strip()
    elif channel == "price":
        price = text
    else:
        raise ValueError(channel)

    return {
        "item_id": row.get("itemID", ""),
        "source_item_id": row.get("itemID", ""),
        "source": "duplicates2016",
        "category_id": row.get("categoryID", ""),
        "title_orig": row.get("title") or "",
        "description_orig": row.get("description") or "",
        "title": title,
        "description": description,
        "price": price,
        "images_array": row.get("images_array") or "",
        "y_true": 1,
        "label_status": "violation",
        "label_source": "synthetic",
        "difficulty": "surface",
        "rule_id": rule_id,
        "rule_point": point,
        "group": group,
        "channel": channel,
        "obfuscation": "none",
        "insert_text": text,
        "match_cosine": round(float(cosine), 4),
        "matched_title_allow": matched_allow or "any_card",
        "embed_model": MODEL_NAME,
        "embed_on": "title",
    }


def iter_iteminfo(zip_path: Path) -> Iterable[dict]:
    outer = zipfile.ZipFile(zip_path)
    text = io.TextIOWrapper(outer.open(outer.namelist()[0]), encoding="utf-8", newline="")
    reader = csv.DictReader(text)
    try:
        for row in reader:
            yield row
    finally:
        text.close()
        outer.close()


def collect_recall_pools(
    zip_path: Path,
    rules: tuple = SURFACE_RULES,
    per_rule_cap: int = RECALL_CAP_PER_RULE,
    scan_limit: int | None = 800_000,
) -> dict[str, list[dict]]:
    pools: dict[str, list[dict]] = {r[0]: [] for r in rules}
    full = {r[0]: False for r in rules}

    for i, row in enumerate(iter_iteminfo(zip_path), start=1):
        if scan_limit is not None and i > scan_limit:
            break
        if i % 100_000 == 0:
            print(
                f"recall scan {i}, non-empty {sum(1 for v in pools.values() if v)}/{len(rules)}",
                flush=True,
            )
        if all(full.values()):
            break
        for rule in rules:
            rid = rule[0]
            if full[rid]:
                continue
            if title_allow_recall(row, rule[6], rule[3]):
                pools[rid].append(dict(row))
                if len(pools[rid]) >= per_rule_cap:
                    full[rid] = True
    return pools


def _allow_hits(row: dict, allow: tuple[str, ...]) -> str:
    if not allow:
        return "any_card"
    t = _title(row)
    hits = [k for k in allow if _keyword_hit(t, k)]
    return ",".join(hits) if hits else "none"


def generate_surface(
    iteminfo_zip: Path,
    root: Path | None = None,
    n: int = N_SURFACE,
    seed: int = SEED,
    scan_limit: int | None = 800_000,
    cosine_threshold: float = COSINE_THRESHOLD,
) -> list[dict]:
    """title-allow recall → embedding(title) rerank → threshold / skip."""
    rng = random.Random(seed)
    root = root or find_root()
    rules = SURFACE_RULES

    pools = collect_recall_pools(
        iteminfo_zip,
        rules,
        per_rule_cap=max(RECALL_CAP_PER_RULE, n // max(len(rules), 1) + 20),
        scan_limit=scan_limit,
    )

    queries = [r[5] for r in rules]
    q_vecs = encode_texts(queries, root)
    q_by_id = {r[0]: q_vecs[i] for i, r in enumerate(rules)}

    by_item: dict[str, dict] = {}
    for pool in pools.values():
        for row in pool:
            by_item[str(row.get("itemID", ""))] = row
    item_ids = list(by_item.keys())
    # только title
    item_texts = [(by_item[i].get("title") or "").strip() for i in item_ids]
    print(f"recall кандидатов: {len(item_ids)} (embed по title)", flush=True)

    if item_ids:
        item_vecs = encode_texts(item_texts, root)
        item_vec_by_id = {item_ids[i]: item_vecs[i] for i in range(len(item_ids))}
    else:
        item_vec_by_id = {}

    scored: dict[str, list[tuple[float, dict, str]]] = {}
    skipped: list[str] = []

    for rule in rules:
        rid = rule[0]
        pool = pools[rid]
        if not pool:
            skipped.append(rid)
            continue
        q = q_by_id[rid]
        rows_m, mat, allows = [], [], []
        for row in pool:
            iid = str(row.get("itemID", ""))
            if iid not in item_vec_by_id:
                continue
            rows_m.append(row)
            mat.append(item_vec_by_id[iid])
            allows.append(_allow_hits(row, rule[6]))
        if not mat:
            skipped.append(rid)
            continue
        scores = cosine_one_to_many(q, np.stack(mat, axis=0))
        ranked = sorted(
            (
                (float(scores[j]), rows_m[j], allows[j])
                for j in range(len(rows_m))
                if float(scores[j]) >= cosine_threshold
            ),
            key=lambda x: x[0],
            reverse=True,
        )
        if not ranked:
            skipped.append(rid)
            print(f"skip {rid}: нет пар с cosine>={cosine_threshold}", flush=True)
            continue
        scored[rid] = ranked
        print(f"{rid}: recall={len(pool)} pass={len(ranked)} best={ranked[0][0]:.3f}", flush=True)

    available_rules = [r for r in rules if r[0] in scored]
    if not available_rules:
        raise RuntimeError(
            "Ни одно правило не прошло порог cosine. "
            f"threshold={cosine_threshold}. Ослабьте порог или расширьте title_allow."
        )
    if skipped:
        print("пропуск правил:", skipped, flush=True)

    per = n // len(available_rules)
    extra = n % len(available_rules)
    generated: list[dict] = []
    rule_list = list(available_rules)
    rng.shuffle(rule_list)

    for i, rule in enumerate(rule_list):
        need = per + (1 if i < extra else 0)
        ranked = scored[rule[0]]
        picks: list[tuple[float, dict, str]] = []
        used: set[str] = set()
        for cos, row, allow in ranked:
            iid = str(row.get("itemID", ""))
            if iid in used:
                continue
            picks.append((cos, row, allow))
            used.add(iid)
            if len(picks) >= need:
                break
        while len(picks) < need:
            picks.append(ranked[len(picks) % len(ranked)])
        for cos, row, allow in picks[:need]:
            generated.append(apply_surface(row, rule, cos, allow))

    rng.shuffle(generated)
    generate_surface.last_skipped = skipped  # type: ignore[attr-defined]
    generate_surface.last_pool_sizes = {rid: len(pools[rid]) for rid in pools}  # type: ignore[attr-defined]
    generate_surface.last_threshold = cosine_threshold  # type: ignore[attr-defined]
    return generated


def write_surface_csv(rows: list[dict], out_csv: Path, out_meta: Path | None = None) -> dict:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0].keys())
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    by_point: dict[str, int] = defaultdict(int)
    by_channel: dict[str, int] = defaultdict(int)
    by_rule: dict[str, int] = defaultdict(int)
    cosines = [float(g.get("match_cosine") or 0) for g in rows]
    for g in rows:
        by_point[g["rule_point"]] += 1
        by_channel[g["channel"]] += 1
        by_rule[g["rule_id"]] += 1

    meta = {
        "seed": SEED,
        "n": len(rows),
        "difficulty": "surface",
        "match": "strict title_allow → embed(title) rerank → cosine threshold",
        "embed_model": MODEL_NAME,
        "embed_on": "title",
        "cosine_threshold": getattr(generate_surface, "last_threshold", COSINE_THRESHOLD),
        "cosine_min": min(cosines) if cosines else None,
        "cosine_median": float(np.median(cosines)) if cosines else None,
        "n_templates": len(SURFACE_RULES),
        "skipped_rules": list(getattr(generate_surface, "last_skipped", []) or []),
        "pool_sizes": dict(getattr(generate_surface, "last_pool_sizes", {}) or {}),
        "by_rule_point": dict(sorted(by_point.items())),
        "by_channel": dict(by_channel),
        "by_rule_id": dict(sorted(by_rule.items())),
        "out_csv": str(out_csv),
        "emb_cache": "data/interim/emb_cache",
    }
    if out_meta is not None:
        out_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def default_paths(root: Path) -> tuple[Path, Path, Path]:
    z = root / "data" / "raw" / "avito-duplicate-ads-detection" / "ItemInfo_train.csv.zip"
    out = root / "data" / "interim" / "surface_violations_150.csv"
    meta = root / "data" / "interim" / "surface_violations_150_meta.json"
    return z, out, meta


def find_root(start: Path | None = None) -> Path:
    root = (start or Path.cwd()).resolve()
    for cand in [root, *root.parents]:
        if (cand / "requirements.txt").is_file() and (
            cand / "data" / "raw" / "avito-duplicate-ads-detection"
        ).is_dir():
            return cand
    return root


if __name__ == "__main__":
    root = find_root()
    z, out, meta_path = default_paths(root)
    rows = generate_surface(z, root=root, n=N_SURFACE, seed=SEED)
    meta = write_surface_csv(rows, out, meta_path)
    print(json.dumps({"n": meta["n"], "skipped": meta["skipped_rules"], "out": str(out)}, ensure_ascii=False))
