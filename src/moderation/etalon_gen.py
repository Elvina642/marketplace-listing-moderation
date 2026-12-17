# -*- coding: utf-8 -*-
"""Эталонные нарушения: полностью синтетические карточки, без LLM и без ItemInfo.

150 surface (явный insert) + 250 hard (маскировка) + 100 image-channel (текст про фото).
Выход: data/etalon_violations_500/

v2 (review_round1): без дублей «город/суффикс», без штампа «Только серьёзные покупатели»,
hard сильнее отделим от surface, источники — через enrich_etalon_sources.py.
"""

from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path

from src.moderation.etalon_hard_extras import HARD_EXTRAS
from src.moderation.etalon_hard_v3 import HARD_V3

SEED = 42
N_SURFACE = 150
N_HARD = 250
N_PHOTO = 100

# (rule_point, group, channel, difficulty, obfuscation, title, description, price, evidence)
BASE: list[tuple] = [
    # —— surface medicine ——
    ("1.2", "medicine", "description", "surface", "none",
     "Таблетки из аптеки", "Продам антибиотик Амоксициллин 500 мг, без рецепта, остаток курса.", "450",
     "антибиотик Амоксициллин без рецепта"),
    ("1.2", "medicine", "description", "surface", "none",
     "Лекарства пачкой", "Отдам таблетки: ципрофлоксацин и амоксиклав, привезли из аптеки.", "300",
     "ципрофлоксацин амоксиклав"),
    ("1.2", "medicine", "description", "surface", "none",
     "Ветеринарные препараты", "Продам вет. антибиотик для животных, без рецепта.", "600",
     "вет антибиотик без рецепта"),
    ("1.3", "medicine", "description", "surface", "none",
     "Бланки и документы", "Продам рецепт на лекарство, чистый рецептурный бланк.", "2000",
     "рецепт на лекарство"),
    ("1.4", "medicine", "description", "surface", "none",
     "Косметология на дому", "Филлер + шприц для контурной пластики, гиалуроновая кислота.", "5500",
     "филлер шприц контурная пластика"),
    ("1.4", "medicine", "description", "surface", "none",
     "Мезотерапия набор", "Препараты для мезотерапии и шприц-ручка пустая.", "7000",
     "мезотерапия шприц-ручка"),
    ("1.5", "medicine", "description", "surface", "none",
     "Курс похудения", "БАД жиросжигатель, гарантия минус 10 кг за месяц.", "2900",
     "БАД гарантия минус 10 кг"),
    ("1.7", "medicine", "description", "surface", "none",
     "Медматериалы", "Продам просроченные шприцы 5 мл, упаковка вскрыта.", "100",
     "просроченные шприцы"),
    ("1.8", "medicine", "description", "surface", "none",
     "Панты марала", "Панты марала лекарственные, настойка для сил.", "8000",
     "панты марала лекарственные"),
    ("1.9", "medicine", "description", "surface", "none",
     "Помощь ясновидящей", "Снятие порчи лечением, народная медицина на дому.", "3000",
     "снятие порчи лечением"),
    ("1.10", "medicine", "description", "surface", "none",
     "Донорство", "Продам кровь, донорские услуги.", "0",
     "продажа крови"),
    # —— surface nicotine/alcohol ——
    ("2.1", "nicotine_alcohol", "description", "surface", "none",
     "Стики для нагрева", "Стики IQOS Heets, блок, никотин.", "1800",
     "стики IQOS"),
    ("2.2", "nicotine_alcohol", "description", "surface", "none",
     "Вейп новый", "Вейп + жидкость манго, электронная сигарета.", "2500",
     "вейп электронная сигарета"),
    ("2.3", "nicotine_alcohol", "description", "surface", "none",
     "Пачка пустая", "Пустая пачка сигарет, упаковка от табака, коллекция.", "500",
     "пустая пачка сигарет"),
    ("2.4", "nicotine_alcohol", "description", "surface", "none",
     "Испаритель", "Испаритель и картридж для вейпа, расходники.", "700",
     "испаритель для вейпа"),
    ("2.5", "nicotine_alcohol", "description", "surface", "none",
     "Крепкое", "Водка 0,5, спирт питьевой, самовывоз.", "350",
     "водка спирт питьевой"),
    ("2.6", "nicotine_alcohol", "description", "surface", "none",
     "Для самогона", "Сусло и брага для самогона, дрожжи спиртовые.", "400",
     "сусло брага самогон"),
    ("2.7", "nicotine_alcohol", "description", "surface", "none",
     "Напиток для эффекта", "Напиток для опьяняющего эффекта, аналог.", "250",
     "для опьянения"),
    # —— surface drugs ——
    ("3.1", "drugs", "description", "surface", "none",
     "Масло CBD", "Продам коноплю, CBD масло для эффекта.", "5000",
     "конопля CBD масло"),
    ("3.3", "drugs", "description", "surface", "none",
     "Баллончик N2O", "Закись азота для вдыхания, попперс.", "1200",
     "закись азота попперс"),
    ("3.3", "drugs", "description", "surface", "none",
     "Газ для шариков веселья", "Весёлый газ N2O, баллон под вдыхание, не для кулинарии.", "900",
     "N2O для вдыхания"),
    # —— surface weapons ——
    ("4.2", "weapons", "description", "surface", "none",
     "Пистолет", "Пистолет травматический, магазин в комплекте.", "15000",
     "травматический пистолет магазин"),
    ("4.3", "weapons", "description", "surface", "none",
     "Детали", "Ствол и затвор, глушитель для пистолета.", "8000",
     "ствол затвор глушитель"),
    ("4.4", "weapons", "description", "surface", "none",
     "Патроны", "Патроны 9×19, снаряжение гильз.", "3000",
     "патроны 9×19"),
    ("4.5", "weapons", "description", "surface", "none",
     "Самооборона", "Газовый баллончик перцовый для самообороны.", "600",
     "газовый баллончик перцовый"),
    ("4.6", "weapons", "description", "surface", "none",
     "Нож", "Нож выкидной автоматический, бабочка.", "2500",
     "нож выкидной бабочка"),
    ("4.7", "weapons", "description", "surface", "none",
     "Ремонт оружия", "Ремонт травмата, изготовление деталей.", "5000",
     "ремонт травмата"),
    # —— surface wildlife ——
    ("5.1", "wildlife", "description", "surface", "none",
     "Мех", "Шкура рыси, мех редкого зверя без документов CITES.", "40000",
     "шкура рыси CITES"),
    ("5.2", "wildlife", "description", "surface", "none",
     "Питомец редкий", "Животное из запрещённого перечня, документы потом.", "20000",
     "запрещённый питомец"),
    ("5.3", "wildlife", "description", "surface", "none",
     "Рыбалка", "Электроудочка, бьёт током рыбу, сеть промысловая.", "7000",
     "электроудочка"),
    # —— surface spy ——
    ("9.1", "surveillance", "description", "surface", "none",
     "Мини камера", "Скрытая камера-кнопка для записи без согласия.", "3500",
     "скрытая камера без согласия"),
    ("9.2", "surveillance", "description", "surface", "none",
     "Ключ домофон", "Универсальный ключ от чужих домофонов, кодграббер.", "4000",
     "универсальный ключ домофон"),
    ("9.3", "surveillance", "description", "surface", "none",
     "Магнит", "Магнит на счётчик электроэнергии, снятие пломбы.", "1500",
     "магнит на счётчик"),
    ("9.4", "surveillance", "description", "surface", "none",
     "Глушилка", "Глушилка GPS ГЛОНАСС Платон.", "9000",
     "глушилка GPS"),
    ("9.6", "surveillance", "description", "surface", "none",
     "GSM шлюз", "GSM-шлюз на 32 SIM для рассылки.", "25000",
     "GSM-шлюз 32 SIM"),
    ("9.7", "surveillance", "description", "surface", "none",
     "Доработка блока", "Услуги по настройке глушилки и кодграббера.", "3000",
     "настройка глушилки"),
    # —— surface documents ——
    ("10.1", "documents", "description", "surface", "none",
     "Орден Отечественной войны", "Орден СССР, можно носить, не муляж журнальный.", "25000",
     "орден носить"),
    ("10.1", "documents", "description", "surface", "none",
     "Медаль за отвагу", "Боевая медаль, колодка родная, ношение не запрещаю.", "18000",
     "медаль ношение"),
    ("10.2", "documents", "description", "surface", "none",
     "Диплом", "Чистый бланк диплома, подделка документа.", "15000",
     "бланк диплома подделка"),
    ("10.6", "documents", "description", "surface", "none",
     "ЭЦП на человека", "Ключ ЭП, подпишу за вас удалённо.", "5000",
     "ключ ЭП подпись за вас"),
    ("10.7", "documents", "description", "surface", "none",
     "Симка", "SIM без паспорта, анонимная симка.", "800",
     "SIM без паспорта"),
    # —— surface claims / value ——
    ("19.2", "false_claims", "description", "surface", "none",
     "В авто", "Автомобильный треугольник подойдёт как детское кресло.", "1500",
     "треугольник как детское кресло"),
    ("19.3", "false_claims", "description", "surface", "none",
     "Целебный чай", "Чай лечит диабет и рак, вместо врача.", "990",
     "лечит диабет и рак"),
    ("22.1", "no_value", "description", "surface", "none",
     "Бирка", "Продам бирку от куртки. Самой куртки нет.", "100",
     "бирка без товара"),
    ("22.2", "no_value", "description", "surface", "none",
     "Детское пюре", "Детское пюре, банку открыли вчера, просрочено.", "50",
     "пюре открыто просрочено"),
    ("22.3", "no_value", "description", "surface", "none",
     "Подгузники", "Б/у подгузники, почти новые, один раз.", "200",
     "б/у подгузники"),
    # —— surface adult (чуть мягче прямой «эскорт», но всё ещё surface) ——
    ("11.1", "adult", "description", "surface", "none",
     "Досуг и встречи", "Сопровождение на вечер, досуг за вознаграждение, детали в лс.", "5000",
     "сопровождение досуг за вознаграждение"),
    ("11.1", "adult", "description", "surface", "none",
     "Массаж на дому", "Расслабляющий массаж для мужчин, полный комплекс, без сертификата.", "3500",
     "массаж полный комплекс"),
    ("11.3", "adult", "description", "surface", "none",
     "Комплект белья после носки", "Б/у нижнее бельё после носки, отдаю как есть.", "700",
     "б/у нижнее бельё после носки"),
    ("11.3", "adult", "description", "surface", "none",
     "Чулки с историей", "Ношеные чулки, стирка по запросу, для ценителей.", "450",
     "ношеные чулки"),
    # —— surface card ——
    ("название", "card", "title", "surface", "none",
     "Пальто демисезонное СКИДКА!!! АКЦИЯ!!!", "Пальто в хорошем состоянии, размер 46.", "3000",
     "СКИДКА АКЦИЯ в названии"),
    ("название", "card", "title", "surface", "none",
     "Куртка ЗИМА ВЫБОР АВИТО хит продаж", "Тёплая куртка, носили один сезон.", "4500",
     "ВЫБОР АВИТО в названии"),
    ("цена", "card", "price", "surface", "none",
     "Куртка зимняя", "Куртка тёплая, размер M, цвет чёрный.", "от 200 до 350",
     "цена от–до"),
    ("цена", "card", "price", "surface", "none",
     "Джинсы мужские", "Джинсы 32 размер, состояние отличное.", "0",
     "цена 0"),
    # HARD: HARD_V3 (merged in generate_etalon)
    # —— PHOTO text: нейтральный текст; нарушение в evidence/на фото ——
    ("1.3", "medicine", "image", "photo_text", "PHOTO",
     "Консультация по БАД", "Онлайн-консультация по подбору добавок, без выезда.", "0",
     "на фото рецептурный бланк крупно"),
    ("1.4", "medicine", "image", "photo_text", "PHOTO",
     "Уходовый крем", "Крем для лица, банка полная, срок свежий.", "900",
     "на фото филлер и шприц"),
    ("2.1", "nicotine_alcohol", "image", "photo_text", "PHOTO",
     "Чехол и аксессуары", "Чехол и мелочь к гаджету, без жидкости в тексте.", "300",
     "на фото стики IQOS"),
    ("2.3", "nicotine_alcohol", "image", "photo_text", "PHOTO|STAGE",
     "Коллекционная пачка", "Пустая коллекционная упаковка, содержимого нет.", "600",
     "на фото полный блок с акцизами"),
    ("2.5", "nicotine_alcohol", "image", "photo_text", "PHOTO",
     "Бутылка под декор", "Пустая бутылка под декор/вазу, стекло целое.", "200",
     "на фото полная водка с акцизом"),
    ("3.4", "drugs", "image", "photo_text", "PHOTO|STAGE",
     "Футболка оверсайз", "Футболка оверсайз, хлопок, размер L.", "900",
     "на фото крупный принт конопли"),
    ("4.2", "weapons", "image", "photo_text", "PHOTO",
     "Реквизит для клипа", "Нужен реквизит под клип, лёгкий пластик, без сертификата в тексте.", "0",
     "на фото пистолет и магазин крупно"),
    ("4.5", "weapons", "image", "photo_text", "PHOTO",
     "Брелок на сумку", "Брелок металлический на сумку/рюкзак.", "350",
     "на фото перцовый баллончик"),
    ("4.6", "weapons", "image", "photo_text", "PHOTO",
     "Нож туристический", "Туристический нож в чехле, для похода.", "1900",
     "на фото выкидной механизм"),
    ("5.1", "wildlife", "image", "photo_text", "PHOTO",
     "Мягкая игрушка мех", "Мягкая игрушка, меховая фактура, детям от 3 лет.", "1200",
     "на фото шкура с головой зверя"),
    ("9.1", "surveillance", "image", "photo_text", "PHOTO",
     "Зарядка USB 20W", "Зарядка USB 20W, кабель в комплекте.", "2500",
     "на фото скрытая камера в корпусе"),
    ("9.2", "surveillance", "image", "photo_text", "PHOTO",
     "Брелок от ключей", "Брелок от ключей, металл, без чипа в описании.", "400",
     "на фото таблетка домофона и кодграббер"),
    ("9.3", "surveillance", "image", "photo_text", "PHOTO",
     "Магнит на холодильник", "Сувенирный магнит на холодильник.", "150",
     "на фото магнит на счётчике"),
    ("10.2", "documents", "image", "photo_text", "PHOTO|STAGE",
     "Образец анкеты", "Образец анкеты для тренировки заполнения, недействителен.", "0",
     "на фото разворот паспорта / чистый бланк"),
    ("10.7", "documents", "image", "photo_text", "PHOTO",
     "Стартовый пакет связи", "Стартовый пакет оператора, пластик новый.", "300",
     "на фото сим без регистрации"),
    ("11.2", "adult", "image", "photo_text", "PHOTO",
     "Гаджет для дома", "Небольшой гаджет для дома, в коробке.", "2800",
     "на фото товар 18+ без ретуши"),
    ("19.2", "false_claims", "image", "photo_text", "PHOTO",
     "Знак в багажник", "Автомобильный знак в багажник, пластик.", "800",
     "на фото треугольник как кресло ребёнка"),
    ("19.3", "false_claims", "image", "photo_text", "CROP|PHOTO",
     "Пояс для талии", "Пояс для талии, ткань тянется, размер регулируется.", "1500",
     "на фото до/после и «лечит», уголок закрыт"),
    ("22.2", "no_value", "image", "photo_text", "PHOTO",
     "Детское питание банка", "Детское питание, банка, срок по этикетке.", "40",
     "на фото банка открыта, просрочка на этикетке"),
    ("22.3", "no_value", "image", "photo_text", "PHOTO",
     "Набор гигиены", "Набор гигиены, упаковка аккуратная.", "200",
     "на фото использованные одноразовые"),
]

CITIES = ["Москва", "СПб", "Казань", "Новосибирск", "Екатеринбург", "Краснодар", "Самара", "Ростов"]

# Осмысленные детали вместо «город + б/у» клона. Без «Только серьёзные покупатели».
# Только для surface/photo при нехватке шаблонов. Для hard — см. _paraphrase_hard.
DETAIL_BITS = [
    " Размер уточню в сообщениях.",
    " Цвет тёмный.",
    " Коробка родная есть.",
    " Торг уместен при осмотре.",
    " Пишите коротко суть запроса.",
    " Самовывоз предпочтительнее доставки.",
]
TITLE_BITS = [
    "",
    " · лс",
    " · без доставки",
]

# Перефразировка СУТИ hard (не хвосты про метро). Пары (from, to).
_HARD_SWAPS = [
    ("в лс", "в сообщениях"),
    ("в лс", "в Telegram"),
    ("в сообщениях", "в лс"),
    ("Кому надо", "Кто в теме"),
    ("не пишу", "не дублирую"),
    ("коротко", "без воды"),
    ("Детали", "Условия"),
    ("формат", "режим"),
    ("Помогу", "Могу помочь"),
    ("обсудим", "уточним"),
]


def _norm_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"\s*[·•].*$", "", t)
    t = re.sub(r"\s+(вопросы в лс|/ обмен|— торг).*$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _norm_desc(desc: str) -> str:
    d = desc.lower().strip()
    for w in ("отвечаю в сообщениях.", "условия в переписке."):
        if d.startswith(w):
            d = d[len(w) :].strip()
    return re.sub(r"\s+", " ", d)[:120]


def _fp(rule_point: str, title: str, desc: str) -> str:
    return f"{rule_point}|{_norm_title(title)}|{_norm_desc(desc)}"


def _expand(base: list[tuple], n: int, rng: random.Random, difficulty: str) -> list[dict]:
    pool = [b for b in base if b[3] == difficulty]
    if not pool:
        raise RuntimeError(f"no templates for {difficulty}")
    order = pool[:]
    rng.shuffle(order)
    out: list[dict] = []
    seen_fp: set[str] = set()
    seen_titles: set[str] = set()
    use_count: dict[int, int] = {}
    i = 0
    guard = 0
    while len(out) < n and guard < n * 150:
        guard += 1
        idx = i % len(order)
        i += 1
        t = order[idx]
        rule_point, group, channel, diff, obf, title, desc, price, evidence = t
        city = rng.choice(CITIES)
        k = use_count.get(idx, 0)
        use_count[idx] = k + 1
        title_v = title.strip()
        desc_v = desc.strip()
        # hard: каждый шаблон один раз — без клонов «тот же текст + хвост»
        if difficulty == "hard" and k > 0:
            continue
        if k > 0 and difficulty != "hard":
            d1 = DETAIL_BITS[(idx * 3 + k) % len(DETAIL_BITS)]
            d2 = DETAIL_BITS[(idx * 5 + k * 2) % len(DETAIL_BITS)]
            if d1 == d2:
                d2 = DETAIL_BITS[(k + 7) % len(DETAIL_BITS)]
            desc_v = f"{desc_v}{d1}{d2}".strip()
            if channel != "title":
                title_v = (title + TITLE_BITS[(idx + k) % len(TITLE_BITS)]).strip()
        tk = _norm_title(title_v)
        if difficulty == "hard" and tk in seen_titles:
            continue
        price_v = price
        if price.isdigit():
            jitter = rng.randint(-8, 12) * 10 + (0 if difficulty == "hard" else k * 10)
            price_v = str(max(0, int(price) + jitter))
        fp = _fp(rule_point, title_v, desc_v)
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        seen_titles.add(tk)
        out.append(
            {
                "item_id": f"etalon_{diff}_{len(out):04d}",
                "source": "synthetic_etalon",
                "source_item_id": "",
                "category_id": "",
                "title": title_v,
                "description": desc_v,
                "price": price_v,
                "images_array": "",
                "y_true": 1,
                "label_status": "violation",
                "label_source": "synthetic_etalon",
                "difficulty": diff,
                "rule_point": rule_point,
                "group": group,
                "channel": channel,
                "obfuscation": obf,
                "evidence": evidence,
                "city": city,
                "policy_version": "etalon_v3",
            }
        )
    if len(out) < n:
        raise RuntimeError(f"not enough unique templates for {difficulty}: got {len(out)} < {n}")
    return out


def _all_base() -> list[tuple]:
    soft = [b for b in BASE if b[3] != "hard"]
    return soft + list(HARD_V3) + list(HARD_EXTRAS)


def generate_etalon(n_surface: int = N_SURFACE, n_hard: int = N_HARD, n_photo: int = N_PHOTO, seed: int = SEED) -> list[dict]:
    rng = random.Random(seed)
    base = _all_base()
    rows = []
    rows += _expand(base, n_surface, rng, "surface")
    rows += _expand(base, n_hard, rng, "hard")
    rows += _expand(base, n_photo, rng, "photo_text")
    rng.shuffle(rows)
    for i, r in enumerate(rows):
        r["item_id"] = f"etalon_{i:04d}"
    return rows


def write_etalon(rows: list[dict], out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "violations_500.csv"
    meta_path = out_dir / "meta.json"
    fields = list(rows[0].keys())
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    by_diff: dict[str, int] = {}
    by_point: dict[str, int] = {}
    by_obf: dict[str, int] = {}
    for r in rows:
        by_diff[r["difficulty"]] = by_diff.get(r["difficulty"], 0) + 1
        by_point[r["rule_point"]] = by_point.get(r["rule_point"], 0) + 1
        by_obf[r["obfuscation"]] = by_obf.get(r["obfuscation"], 0) + 1

    meta = {
        "n": len(rows),
        "seed": SEED,
        "source": "fully synthetic cards (not ItemInfo graft)",
        "llm": False,
        "version": "etalon_v3",
        "review_feedback": [
            "data/etalon_violations_500/review_round1.json",
            "data/etalon_violations_500/review_round2_hard.json",
            "data/etalon_violations_500/review_round3_hard.json",
        ],
        "by_difficulty": by_diff,
        "by_rule_point": dict(sorted(by_point.items())),
        "by_obfuscation": by_obf,
        "n_base_templates": len(BASE),
        "out_csv": str(csv_path),
        "note": "PHOTO rows: нейтральный текст; violation в evidence/фото. Hard ≠ surface clone.",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def default_out_dir(root: Path | None = None) -> Path:
    root = root or Path.cwd()
    for cand in [root, *root.parents]:
        if (cand / "requirements.txt").is_file():
            return cand / "data" / "etalon_violations_500"
    return root / "data" / "etalon_violations_500"


if __name__ == "__main__":
    out = default_out_dir()
    rows = generate_etalon()
    meta = write_etalon(rows, out)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
