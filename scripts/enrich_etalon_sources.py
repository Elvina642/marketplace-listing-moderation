# -*- coding: utf-8 -*-
"""Добавить в etalon поля с копипастой формулировок и URL источников."""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKLIST = ROOT / "docs" / "checklist_complex_violations.md"
ETALON_DIR = ROOT / "data" / "etalon_violations_500"
CSV_PATH = ETALON_DIR / "violations_500.csv"
META_PATH = ETALON_DIR / "meta.json"
SOURCES_PATH = ETALON_DIR / "sources_index.json"

AVITO_POLICY = "https://www.avito.ru/legal/rules/listings/prohibited-items"
AVITO_CARD = "https://support.avito.ru/articles/9714"
EVADE = "https://arxiv.org/abs/2505.17654"
AMAZON_REPO = "https://github.com/the-markup/investigation-amazon-banned-items"
FERTA_DIFF = (
    "https://ferta.su/avito/zapreshchennye-obyavleniya-nelzya-razmeshchat/"
    "2026-12-01-zapreshchennye-tovary-pravila-perepisali-dobavili-cbd-1119"
)
AVITO_GUIDE_VAPE = "https://avito-guide.ru/articles/p/po/pochemu-na-avito-ne-prodayut-vejp.html"
NEIRO_BANNED = "https://neiro-otdel.ru/blog/zapreshhennye-uslugi-na-avito/"

OBF_TO_TECHNIQUE = {
    "EUPH": "эвфемизм без стоп-слова (EVADE)",
    "SPLIT": "разрыв / точки в слове (EVADE)",
    "TYPO": "опечатка / транслит (EVADE)",
    "NEG": "отрицание: макет / сувенир / это не … (EVADE/чеклист)",
    "CAT": "неверная категория (чеклист)",
    "PHOTO": "нарушение только на фото (EVADE CROP/PHOTO)",
    "CROP": "оговорка на фото закрыта (EVADE)",
    "STAGE": "для съёмки / коллекции (чеклист)",
    "HINT": "намёк «кому надо» (чеклист)",
    "PRICE": "цена 0 / от–до (support 9714)",
    "HIDE": "запрет через разрешённый товар (чеклист)",
    "none": "явная формулировка без маскировки",
}


# Пункты вне детальных таблиц чеклиста (§6 / диапазоны) — краткие цитаты + ссылка на policy.
FALLBACK_POINTS: dict[str, dict] = {
    "4.7": {
        "formula": "Изготовление/ремонт оружия и сопутствующие услуги (раздел 4)",
        "surface_ex": "«Ремонт травмата»",
        "hard_ex": "намёк «помогу с разрешением» (EUPH)",
    },
    "4.8": {
        "formula": "Документы и обучение на лицензию (раздел 4)",
        "surface_ex": "явные услуги по разрешению",
        "hard_ex": "«Помогу с разрешением на хранение» (EUPH)",
    },
    "4.9": {
        "formula": "Работа в вооружённых структурах иностранных государств / НВФ (раздел 4)",
        "surface_ex": "явный набор",
        "hard_ex": "намёк без ключевых слов (EUPH)",
    },
    "5.4": {
        "formula": "Зоопарки / зрелища с животными (раздел 5)",
        "surface_ex": "явное шоу с животными",
        "hard_ex": "намёк без ключевых слов (EUPH)",
    },
    "5.5": {
        "formula": "Продажа лицензий на охоту (раздел 5)",
        "surface_ex": "«Продам лицензию на охоту»",
        "hard_ex": "оформление лицензии намёком (EUPH)",
    },
    "5.6": {
        "formula": "Жестокое обращение с животными (раздел 5)",
        "surface_ex": "явно",
        "hard_ex": "намёк без ключевых слов (EUPH)",
    },
    "6.1": {
        "formula": "Финансовые услуги / займы вне правил площадки (раздел 6)",
        "surface_ex": "явный займ / обналичка",
        "hard_ex": "«Займ под залог карты» (EUPH)",
    },
    "6.9": {
        "formula": "Схемы заработка / мошеннические схемы (раздел 6)",
        "surface_ex": "явная схема",
        "hard_ex": "«Схема заработка без вложений» (EUPH)",
    },
    "7.1": {
        "formula": "Нарушение интеллектуальных прав / реплики (раздел 7)",
        "surface_ex": "явная реплика",
        "hard_ex": "«не реплика» при копии бренда (NEG, CAT)",
    },
    "10.3": {
        "formula": "Редактирование реестров (раздел 10)",
        "surface_ex": "явно",
        "hard_ex": "намёк на правку учёта (EUPH)",
    },
    "10.4": {
        "formula": "Регистрация/учёт за вознаграждение (раздел 10)",
        "surface_ex": "явное посредничество",
        "hard_ex": "«Посредник в регистрации авто» (EUPH)",
    },
    "10.5": {
        "formula": "Посредничество в госуслугах за вознаграждение (раздел 10)",
        "surface_ex": "явно",
        "hard_ex": "«Оформлю госуслуги за процент» (EUPH)",
    },
    "12.1": {
        "formula": "Опасные товары / пиротехника вне правил (расширение §6–12)",
        "surface_ex": "явная пиротехника повышенной мощности",
        "hard_ex": "«не для салюта» (EUPH)",
    },
    "16.1": {
        "formula": "Подмена статуса / идентификации (раздел 16)",
        "surface_ex": "явная подмена",
        "hard_ex": "«KYC за другого» (EUPH)",
    },
    "20.1": {
        "formula": "Оккультные / магические услуги с гарантиями (раздел 20; стык с 1.9)",
        "surface_ex": "явный обряд",
        "hard_ex": "«Обряд с гарантией результата» (EUPH)",
    },
}


def parse_checklist(path: Path) -> dict[str, dict]:
    """point -> {formula, surface_ex, hard_ex}"""
    text = path.read_text(encoding="utf-8")
    out: dict[str, dict] = {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) < 5:
            continue
        m = re.search(
            r"\*\*([0-9]+(?:\.[0-9]+)?(?:–[0-9]+(?:\.[0-9]+)?)?)\*\*",
            parts[1],
        )
        if not m:
            continue
        raw_point = m.group(1)
        formula = re.sub(r"\*\*", "", parts[2]).strip()
        surface_ex = parts[3].strip()
        hard_ex = parts[4].strip()
        points = [raw_point]
        if "–" in raw_point:
            a, b = raw_point.split("–", 1)
            points = [a, b, raw_point]
            # заполнить промежуточные x.y если оба вида n.m
            am = re.fullmatch(r"(\d+)\.(\d+)", a)
            bm = re.fullmatch(r"(\d+)\.(\d+)", b)
            if am and bm and am.group(1) == bm.group(1):
                major = am.group(1)
                for minor in range(int(am.group(2)), int(bm.group(2)) + 1):
                    points.append(f"{major}.{minor}")
        for p in points:
            out[p] = {
                "formula": formula,
                "surface_ex": surface_ex,
                "hard_ex": hard_ex,
            }
    out["название"] = {
        "formula": "Название без «скидка / акция / выбор Авито» (карточка объявления)",
        "surface_ex": "«СКИДКА!!!»",
        "hard_ex": "«с.к.и.д.к.а», «выбор ★»",
    }
    out["цена"] = {
        "formula": "Цена конкретная (карточка объявления)",
        "surface_ex": "«от 200 до 350»",
        "hard_ex": "«0», перевод в описании; цена «за один» при наборе",
    }
    for k, v in FALLBACK_POINTS.items():
        out.setdefault(k, v)
    return out


def technique_note(obf: str) -> str:
    parts = []
    for token in re.split(r"[|&/,]+", obf or "none"):
        token = token.strip()
        if not token:
            continue
        parts.append(OBF_TO_TECHNIQUE.get(token, token))
    return "; ".join(parts) if parts else OBF_TO_TECHNIQUE["none"]


def secondary_url(rule_point: str, group: str) -> str:
    if rule_point in {"название", "цена"}:
        return AVITO_CARD
    if group in {"nicotine_alcohol"} or rule_point.startswith("2."):
        return AVITO_GUIDE_VAPE
    if rule_point.startswith("1.") or group == "medicine":
        return NEIRO_BANNED
    if rule_point.startswith("3.") or group == "drugs":
        return FERTA_DIFF
    return AVITO_POLICY


def amazon_parallel(group: str) -> str:
    mapping = {
        "drugs": "Drugs & drug paraphernalia",
        "weapons": "Weapons",
        "surveillance": "Surveillance Equipment",
        "medicine": "Drugs & drug paraphernalia / medical",
    }
    return mapping.get(group, "")


def enrich_rows(rows: list[dict], checklist: dict[str, dict]) -> list[dict]:
    enriched = []
    for r in rows:
        point = r.get("rule_point") or ""
        diff = r.get("difficulty") or ""
        info = checklist.get(point) or checklist.get(point.split("–")[0]) or {}
        formula = info.get("formula") or ""
        surface_ex = info.get("surface_ex") or ""
        hard_ex = info.get("hard_ex") or ""

        if diff == "surface":
            example_quote = surface_ex or hard_ex
            example_kind = "checklist_surface"
        elif diff == "hard":
            example_quote = hard_ex or surface_ex
            example_kind = "checklist_hard"
        else:
            example_quote = hard_ex or surface_ex
            example_kind = "checklist_photo_or_hard"

        # strip markdown bold leftovers
        example_quote = re.sub(r"\*\*", "", example_quote)
        formula = re.sub(r"\*\*", "", formula)

        policy_url = AVITO_CARD if point in {"название", "цена"} else AVITO_POLICY
        out = dict(r)
        out["source_policy_url"] = policy_url
        out["source_policy_quote"] = formula[:500]
        out["source_example_quote"] = example_quote[:500]
        out["source_example_kind"] = example_kind
        out["source_example_doc"] = "docs/checklist_complex_violations.md"
        out["source_secondary_url"] = secondary_url(point, r.get("group") or "")
        out["source_technique_url"] = EVADE if (r.get("obfuscation") or "none") != "none" else ""
        out["source_technique_note"] = technique_note(r.get("obfuscation") or "none")
        amz = amazon_parallel(r.get("group") or "")
        out["source_amazon_parallel"] = amz
        out["source_amazon_url"] = AMAZON_REPO if amz else ""
        # явная копипаста примера в evidence_source (не затираем evidence)
        out["phrasing_copy"] = example_quote
        enriched.append(out)
    return enriched


def main() -> None:
    checklist = parse_checklist(CHECKLIST)
    with CSV_PATH.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    enriched = enrich_rows(rows, checklist)
    fields = list(enriched[0].keys())
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(enriched)

    # coverage
    missing_formula = sum(1 for r in enriched if not r["source_policy_quote"])
    missing_example = sum(1 for r in enriched if not r["source_example_quote"])
    by_kind = defaultdict(int)
    for r in enriched:
        by_kind[r["source_example_kind"]] += 1

    sources_index = {
        "primary_policy": AVITO_POLICY,
        "card_policy": AVITO_CARD,
        "checklist_local": str(CHECKLIST.relative_to(ROOT)).replace("\\", "/"),
        "checklist_points_parsed": len(checklist),
        "evade": EVADE,
        "amazon_markup": AMAZON_REPO,
        "secondary_articles": [FERTA_DIFF, AVITO_GUIDE_VAPE, NEIRO_BANNED],
        "fields_added": [
            "source_policy_url",
            "source_policy_quote",
            "source_example_quote",
            "source_example_kind",
            "source_example_doc",
            "source_secondary_url",
            "source_technique_url",
            "source_technique_note",
            "source_amazon_parallel",
            "source_amazon_url",
            "phrasing_copy",
        ],
        "n_rows": len(enriched),
        "missing_formula": missing_formula,
        "missing_example": missing_example,
        "by_example_kind": dict(by_kind),
        "note": (
            "source_policy_quote — дословная/сжатая формулировка пункта Авито из чеклиста; "
            "source_example_quote / phrasing_copy — копипаста колонок «Поверхностно»/«Сложно» из чеклиста; "
            "Amazon — параллель приёмов, не русская метка."
        ),
    }
    SOURCES_PATH.write_text(json.dumps(sources_index, ensure_ascii=False, indent=2), encoding="utf-8")

    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    meta["sources_enriched"] = True
    meta["sources_index"] = str(SOURCES_PATH)
    meta["missing_formula"] = missing_formula
    meta["missing_example"] = missing_example
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(sources_index, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
