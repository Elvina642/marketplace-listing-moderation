"""Smoke: 8 объектов × Gemini / GPT-4o-mini / Qwen3-VL по label_spec_v1."""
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

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "data/etalon_violations_500/label_pilot_100"
OUT = PILOT / "smoke_3models"
N = 8
MODELS = {
    "gemini": "google/gemini-2.5-flash-lite",
    "gpt": "openai/gpt-4o-mini",
    "qwen": "qwen/qwen3-vl-30b-a3b-instruct",
}

import getpass

load_dotenv(ROOT / ".env")
# как в 02_data: env, иначе скрытый ввод
API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
if not API_KEY:
    API_KEY = getpass.getpass("OpenRouter API key: ").strip()
KEY = API_KEY
URL = "https://openrouter.ai/api/v1/chat/completions"
LLM_F = OUT / "llm_cache_smoke.jsonl"
OUT.mkdir(parents=True, exist_ok=True)
LLM_CACHE = (
    {r["key"]: r for r in map(json.loads, LLM_F.read_text(encoding="utf-8").splitlines())}
    if LLM_F.exists()
    else {}
)
_lock, _http = threading.Lock(), None

FIELDS = ["label_status", "rule_point", "channel", "obfuscation", "evidence"]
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


def llm(messages, model, temperature=0.0, max_tokens=600, rep=0):
    global _http
    key = hashlib.sha256(
        json.dumps([model, messages, temperature, max_tokens, rep], ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    if key in LLM_CACHE:
        return LLM_CACHE[key]
    if not KEY:
        raise RuntimeError("Нет OPENROUTER_API_KEY в .env")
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
        except Exception:
            pass
        time.sleep(2**attempt + np.random.rand())
    else:
        raise RuntimeError(f"{model}: вызов не удался: {getattr(r, 'text', '')[:300]}")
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
        LLM_CACHE[key] = rec
        with open(LLM_F, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def image_uri(path):
    buf = io.BytesIO()
    Image.open(path).convert("L").save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def pick_docs(n=N):
    docs = json.loads((PILOT / "pilot_100.json").read_text(encoding="utf-8"))
    # mix: 2 text viol, 2 photo viol, 2 both viol, 2 ok
    buckets = {
        ("1", "text"): [],
        ("1", "photo"): [],
        ("1", "both"): [],
        ("0", "text"): [],
        ("0", "photo"): [],
        ("0", "both"): [],
    }
    for d in docs:
        buckets[(str(d["y_true"]), d["modality"])].append(d)
    chosen = []
    plan = [
        ("1", "text"),
        ("1", "text"),
        ("1", "photo"),
        ("1", "photo"),
        ("1", "both"),
        ("1", "both"),
        ("0", "photo"),
        ("0", "both"),
    ]
    for key in plan[:n]:
        if buckets[key]:
            chosen.append(buckets[key].pop(0))
    for d in chosen:
        d["doc_id"] = d["item_id"]
        d["image"] = ROOT / d["image_path"] if d.get("image_path") else None
    return chosen


def messages_for(d):
    text = (
        SPEC_V1
        + "\n\nКарточка:\n"
        + f"title: {d.get('title', '')}\n"
        + f"description: {d.get('description', '')}\n"
        + f"price: {d.get('price', '')}\n"
        + f"modality: {d.get('modality', '')}"
    )
    content = [{"type": "text", "text": text}]
    if d.get("image") is not None and Path(d["image"]).exists():
        content.append({"type": "image_url", "image_url": {"url": image_uri(d["image"])}})
    return [{"role": "user", "content": content}]


def label_one(model, d):
    r = llm(messages_for(d), model)
    p = parse_json(r["content"])
    values = {f: p.get(f) for f in FIELDS}
    st = str(values.get("label_status") or "").strip().lower()
    if st not in {"violation", "ok", "unknown", "dispute"}:
        st = "unknown"
    values["label_status"] = st
    return dict(values=values, cost=r["cost"], seconds=r["seconds"])


def main():
    if not KEY:
        raise SystemExit("Нет OPENROUTER_API_KEY (env / getpass)")
    docs = pick_docs(N)
    print("docs", len(docs), [(d["modality"], d["y_true"], d["title"][:40]) for d in docs])

    results = {name: {} for name in MODELS}
    costs = {name: [] for name in MODELS}

    def run_model(name_model):
        name, model = name_model
        out = {}
        for d in docs:
            out[d["doc_id"]] = label_one(model, d)
        return name, out

    with ThreadPoolExecutor(3) as ex:
        for name, out in ex.map(run_model, MODELS.items()):
            results[name] = out
            costs[name] = [v["cost"] for v in out.values()]

    rows = []
    for d in docs:
        row = {
            "item_id": d["item_id"],
            "y_true": d["y_true"],
            "modality": d["modality"],
            "difficulty": d["difficulty"],
            "title": d["title"],
        }
        statuses = []
        for name in MODELS:
            st = results[name][d["doc_id"]]["values"].get("label_status")
            row[f"{name}_status"] = st
            row[f"{name}_rule"] = results[name][d["doc_id"]]["values"].get("rule_point")
            statuses.append(st)
        row["all_agree"] = len(set(statuses)) == 1
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(OUT / "smoke_compare.csv", index=False, encoding="utf-8-sig")
    summary = {
        "n": len(docs),
        "models": MODELS,
        "mean_cost_usd": {k: float(np.mean(v)) if v else None for k, v in costs.items()},
        "total_cost_usd": {k: float(np.sum(v)) if v else None for k, v in costs.items()},
        "agree_all_three": int(df["all_agree"].sum()),
        "pairs": {
            "gemini_gpt": int((df["gemini_status"] == df["gpt_status"]).sum()),
            "gemini_qwen": int((df["gemini_status"] == df["qwen_status"]).sum()),
            "gpt_qwen": int((df["gpt_status"] == df["qwen_status"]).sum()),
        },
    }
    (OUT / "smoke_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(df.to_string(index=False))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
