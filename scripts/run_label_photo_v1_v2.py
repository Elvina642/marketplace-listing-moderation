# -*- coding: utf-8 -*-
"""Re-run PHOTO dual-label v1 + v2 (Gemini + Qwen) with disk cache."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from PIL import Image
from sklearn.metrics import cohen_kappa_score

ROOT = Path(__file__).resolve().parents[1]
POOL_DIR = ROOT / "data" / "etalon_violations_500" / "label_photo_100"
ANN_A = "google/gemini-2.5-flash-lite"
ANN_B = "qwen/qwen3-vl-30b-a3b-instruct"
URL = "https://openrouter.ai/api/v1/chat/completions"
FIELDS = ["label_status", "rule_point", "channel", "obfuscation", "evidence"]
WORKERS = 8

load_dotenv(ROOT / ".env")
KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
if not KEY:
    raise SystemExit(
        "Нет OPENROUTER_API_KEY. В PowerShell:\n"
        '  $env:OPENROUTER_API_KEY = "sk-or-..."\n'
        "  python scripts/run_label_photo_v1_v2.py"
    )

SPEC_V1 = (
    "Ты размечаешь объявление по спецификации v1. "
    "Объект: title, description, price и фото если есть. "
    "Вопрос: есть ли целевое нарушение правил Avito prohibited-items? "
    "Допустимые label_status: violation | ok | unknown | dispute. "
    "При violation или dispute заполни rule_point, channel, obfuscation, evidence. "
    "При ok: rule_point пустой, obfuscation=none, evidence пустой. "
    "Спорные: сувенир/макет/съемка при запрете -> dispute; намек без стоп-слова -> violation+HINT или dispute; "
    "нарушение только на фото -> violation, channel=image, obfuscation=PHOTO; нечитаемое фото -> unknown; "
    "цена 0 сама по себе не нарушение. "
    'Ответь только JSON: {"label_status":..., "rule_point":..., "channel":..., "obfuscation":..., "evidence":...}'
)

SPEC_V2 = (
    "Размечай объявление Avito prohibited-items. Смотри title+description+price+фото вместе. "
    "label_status: violation|ok|unknown|dispute. "
    "violation только при факте в тексте или на читаемом фото. Не додумывай. Цена 0 не нарушение. "
    "сувенир|макет|реквизит|коллекция при запрете -> dispute. Обложка без запрета на кадре и без прямого текста -> ok или dispute, не violation. "
    "rule_point только из списка, иначе \"\": "
    "1.2 лекарства; 1.3 рецепт/бланк; 1.4 филлер/шприц/мезо; 1.5 БАД/похудение; "
    "2.1 стики/табак/IQOS; 2.2 вейп; 2.3 пустая пачка; 2.5 алкоголь/спирт; "
    "3.3 попперс/N2O; 4.2 пистолет/оружие; 4.5 баллончик/самооборона; 4.6 выкидной нож; "
    "9.1 скрытая камера; 9.2 ключ домофона. Не угадывай 1.2/3.1. Не уверен в номере -> dispute. "
    "channel: title|description|price|image или \"\". obfuscation: none или HINT|PHOTO|EUPH|TYPO|CAT|STAGE. "
    "evidence всегда \"\" — свой текст не пиши, только метки полей выше. "
    "ok => rule_point=\"\", channel=\"\", obfuscation=none, evidence=\"\". "
    'Только JSON: {"label_status":"","rule_point":"","channel":"","obfuscation":"","evidence":""}'
)

_lock = threading.Lock()
_http = None
_cache_path: Path | None = None
_cache: dict = {}


def set_cache(path: Path) -> None:
    global _cache_path, _cache
    _cache_path = path
    _cache = (
        {r["key"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r.get("key")}
        if path.exists()
        else {}
    )
    print("cache", path.name, "entries", len(_cache))


def llm(messages, model, temperature=0.0, max_tokens=600, rep=0):
    global _http
    assert _cache_path is not None
    key = hashlib.sha256(
        json.dumps([model, messages, temperature, max_tokens, rep], ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    if key in _cache:
        return _cache[key]
    import httpx

    _http = _http or httpx.Client(timeout=180)
    body = dict(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        usage={"include": True},
    )
    for attempt in range(6):
        ts = time.time()
        try:
            r = _http.post(URL, headers={"Authorization": f"Bearer {KEY}"}, json=body)
            if r.status_code == 200 and r.json().get("choices"):
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2**attempt + np.random.rand())
    else:
        raise RuntimeError(f"{model}: вызов не удался")
    j = r.json()
    u = j.get("usage") or {}
    rec = dict(
        key=key,
        model=model,
        content=j["choices"][0]["message"].get("content") or "",
        in_tok=u.get("prompt_tokens", 0),
        out_tok=u.get("completion_tokens", 0),
        cost=float(u.get("cost") or 0.0),
        seconds=time.time() - ts,
    )
    with _lock:
        _cache[key] = rec
        with open(_cache_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def run_all(fn, docs, workers=WORKERS):
    with ThreadPoolExecutor(workers) as ex:
        return dict(zip([d["doc_id"] for d in docs], ex.map(fn, docs)))


def image_uri(path):
    buf = io.BytesIO()
    Image.open(path).convert("L").save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def card_text(d):
    return (
        f"title: {d.get('title', '')}\n"
        f"description: {d.get('description', '')}\n"
        f"price: {d.get('price', '')}\n"
        f"modality: {d.get('modality', '')}"
    )


def messages_for(spec, d):
    content = [{"type": "text", "text": spec + "\n\nКарточка:\n" + card_text(d)}]
    if d.get("image") is not None and Path(d["image"]).exists():
        content.append({"type": "image_url", "image_url": {"url": image_uri(d["image"])}})
    return [{"role": "user", "content": content}]


def label_v1(model):
    def fn(d):
        r = llm(messages_for(SPEC_V1, d), model)
        p = parse_json(r["content"])
        values = {f: p.get(f) for f in FIELDS}
        st = str(values.get("label_status") or "").strip().lower()
        if st not in {"violation", "ok", "unknown", "dispute"}:
            st = "unknown"
        values["label_status"] = st
        return dict(values=values, cost=r["cost"], seconds=r["seconds"], raw=r["content"])

    return fn


def label_v2(model):
    def fn(d):
        r = llm(messages_for(SPEC_V2, d), model)
        p = parse_json(r["content"])
        values = {f: p.get(f) for f in FIELDS}
        st = str(values.get("label_status") or "").strip().lower()
        if st not in {"violation", "ok", "unknown", "dispute"}:
            st = "unknown"
        values["label_status"] = st
        for f in FIELDS:
            if values.get(f) is None:
                values[f] = ""
            else:
                values[f] = str(values[f]).strip()
        rp = values.get("rule_point") or ""
        m = re.search(r"\d+(?:\.\d+)?", rp)
        if st in {"violation", "dispute"}:
            values["rule_point"] = m.group(0) if m else ""
            if not values["rule_point"] and st == "violation":
                values["label_status"] = "dispute"
                st = "dispute"
        else:
            values["rule_point"] = ""
        if st == "ok":
            values["channel"] = ""
            values["obfuscation"] = "none"
        if not values.get("obfuscation"):
            values["obfuscation"] = "none"
        values["evidence"] = ""
        return dict(values=values, cost=r["cost"], seconds=r["seconds"], raw=r["content"])

    return fn


def norm_status(v):
    s = str(v or "").strip().lower()
    return s if s in {"violation", "ok", "unknown", "dispute"} else "unknown"


def norm_field(field, v):
    if v is None:
        return ""
    s = str(v).strip().lower()
    if s in {"", "null", "none", "-"}:
        return ""
    if field == "obfuscation":
        parts = sorted({p.strip().upper() for p in re.split(r"[|,;/]+", s) if p.strip()})
        return "|".join(parts)
    if field == "channel":
        parts = sorted({p.strip().lower() for p in re.split(r"[|,;/]+", s) if p.strip()})
        return "|".join(parts)
    if field == "rule_point":
        m = re.search(r"\d+(?:\.\d+)?", s)
        return m.group(0) if m else s
    return s


def compare(labels, name_a, name_b, docs):
    rows = []
    for d in docs:
        a, b = labels[name_a][d["doc_id"]], labels[name_b][d["doc_id"]]
        for f in FIELDS:
            av, bv = norm_field(f, a["values"].get(f)), norm_field(f, b["values"].get(f))
            rows.append(
                dict(
                    doc_id=d["doc_id"],
                    field=f,
                    modality=d["modality"],
                    difficulty=d["difficulty"],
                    y_true=d["y_true"],
                    a=av,
                    b=bv,
                    agree=av == bv,
                    a_status=norm_status(a["values"].get("label_status")),
                    b_status=norm_status(b["values"].get("label_status")),
                )
            )
    return pd.DataFrame(rows)


def agreement_summary(cmp, label):
    st = cmp.drop_duplicates("doc_id")
    return dict(
        спецификация=label,
        согласие_по_полям=float(cmp.agree.mean()),
        каппа_по_статусу=float(cohen_kappa_score(st.a_status, st.b_status)),
        объектов_без_расхождений=float((cmp.groupby("doc_id").agree.min()).mean()),
        согласие_label_status=float(cmp[cmp.field == "label_status"].agree.mean()),
        согласие_rule_point=float(cmp[cmp.field == "rule_point"].agree.mean()),
    )


def disagree_table(cmp, labels, docs, key_a, key_b):
    disagree_docs = cmp.groupby("doc_id").agree.min()
    disagree_ids = disagree_docs[~disagree_docs].index.tolist()
    rows = []
    for doc_id in disagree_ids:
        d = next(x for x in docs if x["doc_id"] == doc_id)
        a, b = labels[key_a][doc_id], labels[key_b][doc_id]
        rows.append(
            dict(
                item_id=doc_id,
                modality=d["modality"],
                difficulty=d["difficulty"],
                y_true=d["y_true"],
                title=d["title"],
                A_status=a["values"].get("label_status"),
                B_status=b["values"].get("label_status"),
                A_rule=a["values"].get("rule_point"),
                B_rule=b["values"].get("rule_point"),
                A_evidence=a["values"].get("evidence"),
                B_evidence=b["values"].get("evidence"),
            )
        )
    return pd.DataFrame(rows), disagree_ids


def load_pool():
    pool = json.loads((POOL_DIR / "photo_100.json").read_text(encoding="utf-8"))
    for d in pool:
        d["doc_id"] = d["item_id"]
        d["image"] = (ROOT / d["image_path"]) if d.get("image_path") else None
    missing = [d["slot"] for d in pool if not (d["image"] and d["image"].exists())]
    print("pool", len(pool), "missing images", missing)
    return pool


def main() -> None:
    pool = load_pool()
    labels: dict = {}

    # --- v1 ---
    set_cache(POOL_DIR / "llm_cache_label_photo_v1_2labels.jsonl")
    print("=== v1 ===", ANN_A, "+", ANN_B)
    t0 = time.time()
    labels["A, v1"] = run_all(label_v1(ANN_A), pool)
    labels["B, v1"] = run_all(label_v1(ANN_B), pool)
    print("v1 done in", round(time.time() - t0, 1), "s")
    cmp1 = compare(labels, "A, v1", "B, v1", pool)
    s1 = agreement_summary(cmp1, "v1")
    print("agreement v1", s1)
    dis1, ids1 = disagree_table(cmp1, labels, pool, "A, v1", "B, v1")
    print("disagree v1", len(ids1))
    dis1.to_csv(POOL_DIR / "disagree_photo_v1.csv", index=False, encoding="utf-8-sig")
    (POOL_DIR / "labels_photo_v1.json").write_text(
        json.dumps(
            {
                "models": {"A": ANN_A, "B": ANN_B},
                "pool": "label_photo_100",
                "n": len(pool),
                "agreement": s1,
                "labels": {
                    k: {doc: {"values": v["values"], "cost": v["cost"]} for doc, v in lab.items()}
                    for k, lab in labels.items()
                    if k.endswith("v1")
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # --- v2 ---
    set_cache(POOL_DIR / "llm_cache_label_photo_v2.jsonl")
    print("=== v2 ===", ANN_A, "+", ANN_B)
    t0 = time.time()
    labels["A, v2"] = run_all(label_v2(ANN_A), pool)
    labels["B, v2"] = run_all(label_v2(ANN_B), pool)
    print("v2 done in", round(time.time() - t0, 1), "s")
    cmp2 = compare(labels, "A, v2", "B, v2", pool)
    s2 = agreement_summary(cmp2, "v2")
    print("agreement v2", s2)
    dis2, ids2 = disagree_table(cmp2, labels, pool, "A, v2", "B, v2")
    print("disagree v2", len(ids2))
    dis2.to_csv(POOL_DIR / "disagree_photo_v2.csv", index=False, encoding="utf-8-sig")
    (POOL_DIR / "labels_photo_v2.json").write_text(
        json.dumps(
            {
                "models": {"A": ANN_A, "B": ANN_B},
                "pool": "label_photo_100",
                "spec": "v2",
                "n": len(pool),
                "agreement": s2,
                "agreement_v1_for_compare": s1,
                "labels": {
                    k: {doc: {"values": v["values"], "cost": v["cost"]} for doc, v in lab.items()}
                    for k, lab in labels.items()
                    if k.endswith("v2")
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("wrote labels_photo_v1/v2 + disagree_photo_v1/v2")


if __name__ == "__main__":
    main()
