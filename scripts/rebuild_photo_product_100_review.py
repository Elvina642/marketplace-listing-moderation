"""Rebuild PHOTO-100 pool: real product shots + listing text + accept/reject review page.

- Replace Medical equipment (1.6) with pill/supplement packaging (1.2 / 1.5)
- Attach synthetic Avito-style listing from violations_500.csv
- Write interactive review HTML (accept / reject → download JSON)
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
OUT_DIR = ETALON / "photos_product_100"
MANIFEST_PATH = ETALON / "photo_product_100_manifest.json"
REVIEW_HTML = ETALON / "photo_product_100_review.html"
DECISIONS_PATH = ETALON / "photo_product_100_decisions.json"
VIOLATIONS_CSV = ETALON / "violations_500.csv"

UA = "course-moderation-etalon/1.1 (research; local review pool)"
CTX = ssl._create_unverified_context()
RULE_TITLES = {
    "1.2": "Лекарственные средства (в т.ч. ветеринарные)",
    "1.4": "Препараты инъекционной косметологии / филлеры",
    "1.5": "Биологически активные добавки (БАД)",
    "1.6": "МИ ограниченные в обороте",
    "2.1": "Никотинсодержащая продукция",
    "2.2": "Вейпы / устройства для никотина",
    "2.5": "Алкоголь / спиртосодержащее",
    "4.1": "Взрывчатка / боевое вооружение",
    "4.2": "Оружие (в т.ч. охолощенное / сувенирное)",
    "4.5": "Средства самообороны",
    "4.6": "Ножи-бабочки / скрытого ношения / автоматические",
}


def http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45, context=CTX) as r:
        return json.load(r)


def http_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
        return r.read()


def wiki_category_files(category: str, limit: int = 50) -> list[dict]:
    """Return Wikimedia file pages with direct image URLs (jpeg/png only)."""
    title = category if category.startswith("Category:") else f"Category:{category}"
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "categorymembers",
            "gcmtitle": title,
            "gcmtype": "file",
            "gcmlimit": str(limit),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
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
        mime = ii.get("mime") or ""
        if mime not in ("image/jpeg", "image/png"):
            continue
        url = ii.get("thumburl") or ii.get("url")
        if not url:
            continue
        # strip tracking params
        url = url.split("?")[0]
        name = p.get("title", "").replace("File:", "")
        out.append(
            {
                "title": name,
                "image_url": url,
                "source_page": f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(p.get('title',''))}",
                "mime": mime,
                "width": ii.get("thumbwidth") or ii.get("width"),
                "height": ii.get("thumbheight") or ii.get("height"),
            }
        )
    return out


def off_supplement_products(limit: int = 30) -> list[dict]:
    """Open Food Facts: vitamin / dietary supplement product front photos."""
    q = urllib.parse.urlencode(
        {
            "search_terms": "vitamin supplement",
            "search_simple": "1",
            "action": "process",
            "json": "1",
            "page_size": str(limit),
            "fields": "code,product_name,image_front_url,image_url,categories_tags,countries_tags",
        }
    )
    data = http_json(f"https://world.openfoodfacts.org/cgi/search.pl?{q}")
    out = []
    for p in data.get("products") or []:
        url = p.get("image_front_url") or p.get("image_url")
        if not url or not url.lower().endswith((".jpg", ".jpeg", ".png")):
            # OFF often serves .jpg without extension in path; keep http images
            if not url or "images.openfoodfacts.org" not in url:
                continue
        tags = " ".join(p.get("categories_tags") or [])
        if not any(k in tags for k in ("vitamin", "supplement", "dietary")):
            # still keep if name looks like vitamin
            name = (p.get("product_name") or "").lower()
            if not any(k in name for k in ("vitamin", "витамин", "supplement", "бад", "omega")):
                continue
        out.append(
            {
                "title": p.get("product_name") or p.get("code"),
                "image_url": url,
                "source_page": f"https://world.openfoodfacts.org/product/{p.get('code')}",
                "code": p.get("code"),
            }
        )
    return out


def load_listings() -> dict[tuple[str, str], list[dict]]:
    by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    with VIOLATIONS_CSV.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            diff = row["difficulty"]
            if diff == "photo_text":
                diff = "hard"
            by[(row["rule_point"], diff)].append(
                {
                    "item_id": row["item_id"],
                    "title": row["title"],
                    "description": row["description"],
                    "price": row["price"],
                    "city": row["city"],
                    "rule_point": row["rule_point"],
                    "difficulty": row["difficulty"],
                    "group": row["group"],
                    "channel": row["channel"],
                    "obfuscation": row["obfuscation"],
                    "evidence": row["evidence"],
                    "policy_quote": row["source_policy_quote"],
                }
            )
    return by


def pick_listing(
    by: dict[tuple[str, str], list[dict]],
    rule_point: str,
    difficulty: str,
    used: set[str],
) -> dict | None:
    for key in ((rule_point, difficulty), (rule_point, "hard"), (rule_point, "surface")):
        for row in by.get(key, []):
            if row["item_id"] in used:
                continue
            used.add(row["item_id"])
            return row
    # reuse if exhausted
    for key in ((rule_point, difficulty), (rule_point, "hard"), (rule_point, "surface")):
        pool = by.get(key, [])
        if pool:
            return pool[0]
    return None


def safe_name(prefix: str, image_id: str) -> str:
    return f"{prefix}_{image_id}.jpg"


def download_to(path: Path, url: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 5_000:
        return True
    try:
        data = http_bytes(url)
        if len(data) < 3_000:
            return False
        path.write_bytes(data)
        time.sleep(0.15)
        return True
    except Exception as e:
        print("FAIL", url, e)
        return False


def short_id(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def collect_medicine_candidates(need: int = 20) -> list[dict]:
    cats = [
        "Pill_bottles_and_pills",
        "Medicine_bottles",
        "Dietary_supplements",
        "Vitamin_pills",
        "Pharmaceutical_drugs",
    ]
    seen = set()
    out: list[dict] = []
    for cat in cats:
        try:
            files = wiki_category_files(cat, limit=40)
        except Exception as e:
            print("wiki cat fail", cat, e)
            continue
        for f in files:
            u = f["image_url"]
            if u in seen:
                continue
            # Prefer packaging/bottle product-like filenames; skip lab/diagram-ish
            t = f["title"].lower()
            if any(x in t for x in ("diagram", "structure", "formula", "svg", "logo only")):
                continue
            # Prefer bottles / blister / capsules / vitamins
            score = 0
            for kw in ("bottle", "pill", "capsule", "blister", "vitamin", "supplement", "tablet", "valerian", "advil", "amlodip"):
                if kw in t:
                    score += 1
            if score == 0 and cat not in ("Dietary_supplements", "Vitamin_pills"):
                continue
            kind = "1.5" if any(k in t for k in ("vitamin", "supplement", "valerian", "omega")) else "1.2"
            seen.add(u)
            out.append({**f, "rule_point": kind, "source": "wikimedia_commons", "category": cat})
            if len(out) >= need * 2:
                break
        if len(out) >= need * 2:
            break
    try:
        for p in off_supplement_products(40):
            u = p["image_url"]
            if u in seen:
                continue
            seen.add(u)
            out.append(
                {
                    **p,
                    "rule_point": "1.5",
                    "source": "open_food_facts",
                    "category": "dietary_supplement",
                }
            )
            if len(out) >= need * 3:
                break
    except Exception as e:
        print("OFF fail", e)
    return out


def build_review_html(items: list[dict]) -> str:
    payload = json.dumps(items, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8"/>
<title>PHOTO-100 приёмка · фото ↔ объявление</title>
<style>
:root {{ --ok:#1a6b4a; --no:#a11c1c; --wait:#666; --bg:#f6f4f1; --card:#fff; }}
* {{ box-sizing:border-box }}
body {{ margin:0; font-family:Segoe UI,system-ui,sans-serif; background:var(--bg); color:#1a1a1a }}
header {{ position:sticky; top:0; z-index:5; background:#fff; border-bottom:1px solid #ddd; padding:.75rem 1rem }}
header h1 {{ margin:0; font-size:1.1rem }}
.stats {{ display:flex; gap:1rem; flex-wrap:wrap; margin-top:.4rem; font-size:.9rem }}
.stats b {{ font-variant-numeric:tabular-nums }}
.toolbar {{ display:flex; gap:.5rem; flex-wrap:wrap; margin-top:.55rem }}
button {{ cursor:pointer; border:1px solid #ccc; background:#fff; border-radius:6px; padding:.35rem .7rem; font:inherit }}
button.primary {{ background:#1a1a1a; color:#fff; border-color:#1a1a1a }}
button.accept {{ background:#e8f5ef; border-color:var(--ok); color:var(--ok) }}
button.reject {{ background:#fceaea; border-color:var(--no); color:var(--no) }}
button:disabled {{ opacity:.45; cursor:default }}
.filters label {{ margin-right:.8rem; font-size:.9rem }}
main {{ max-width:1100px; margin:0 auto; padding:1rem }}
.card {{ background:var(--card); border-radius:10px; margin-bottom:1rem; overflow:hidden; border:2px solid #e5e5e5; display:grid; grid-template-columns:minmax(220px,340px) 1fr }}
.card.accepted {{ border-color:var(--ok) }}
.card.rejected {{ border-color:var(--no); opacity:.72 }}
.card img {{ width:100%; height:100%; min-height:220px; max-height:320px; object-fit:contain; background:#eee; display:block }}
.meta {{ padding:1rem; display:flex; flex-direction:column; gap:.45rem }}
.badge {{ display:inline-block; padding:.15rem .45rem; border-radius:4px; font-size:.75rem; font-weight:600 }}
.badge.surface {{ background:#e8f5ef; color:var(--ok) }}
.badge.hard {{ background:#fff1e0; color:#a15c12 }}
.badge.rule {{ background:#eef; color:#334 }}
.badge.dec-ok {{ background:#e8f5ef; color:var(--ok) }}
.badge.dec-no {{ background:#fceaea; color:var(--no) }}
.badge.dec-wait {{ background:#eee; color:var(--wait) }}
.title {{ font-size:1.05rem; font-weight:650; margin:0 }}
.desc {{ margin:0; white-space:pre-wrap; line-height:1.35; font-size:.95rem }}
.small {{ color:#555; font-size:.82rem }}
.actions {{ display:flex; gap:.5rem; margin-top:auto; padding-top:.4rem }}
@media (max-width:760px) {{ .card {{ grid-template-columns:1fr }} .card img {{ max-height:240px }} }}
</style>
</head>
<body>
<header>
  <h1>PHOTO-100 · приёмка фото под объявление и пункт нарушения</h1>
  <p class="small" style="margin:.25rem 0 0">Принимай только если кадр похож на фото товара в объявлении и смыслово стыкуется с пунктом / текстом. Медицина = лекарства / БАДы / упаковки, не лаборатория и не МИ-оборудование.</p>
  <div class="stats">
    <span>Всего: <b id="nTotal">0</b></span>
    <span>Принято: <b id="nOk">0</b></span>
    <span>Отклонено: <b id="nNo">0</b></span>
    <span>Без решения: <b id="nWait">0</b></span>
  </div>
  <div class="toolbar">
    <button class="primary" id="btnExport">Скачать decisions.json</button>
    <button id="btnClear">Сбросить решения</button>
    <span class="filters">
      <label><input type="radio" name="flt" value="all" checked/> все</label>
      <label><input type="radio" name="flt" value="wait"/> без решения</label>
      <label><input type="radio" name="flt" value="accepted"/> принятые</label>
      <label><input type="radio" name="flt" value="rejected"/> отклонённые</label>
      <label><input type="radio" name="flt" value="medicine"/> только медицина</label>
    </span>
  </div>
</header>
<main id="list"></main>
<script>
const ITEMS = {payload};
const KEY = 'photo_product_100_decisions_v2';
function loadDec() {{
  try {{ return JSON.parse(localStorage.getItem(KEY) || '{{}}'); }} catch(e) {{ return {{}}; }}
}}
function saveDec(d) {{ localStorage.setItem(KEY, JSON.stringify(d)); }}
function decisionOf(id, dec) {{ return dec[id] || 'wait'; }}
function render() {{
  const dec = loadDec();
  const flt = (document.querySelector('input[name=flt]:checked') || {{value:'all'}}).value;
  const root = document.getElementById('list');
  root.innerHTML = '';
  let nOk=0,nNo=0,nWait=0;
  ITEMS.forEach((it, idx) => {{
    const d = decisionOf(it.uid, dec);
    if (d==='accepted') nOk++; else if (d==='rejected') nNo++; else nWait++;
    const isMed = ['1.2','1.4','1.5'].includes(it.rule_point);
    if (flt==='wait' && d!=='wait') return;
    if (flt==='accepted' && d!=='accepted') return;
    if (flt==='rejected' && d!=='rejected') return;
    if (flt==='medicine' && !isMed) return;
    const el = document.createElement('article');
    el.className = 'card ' + (d==='wait'?'':d);
    el.innerHTML = `
      <img src="${{it.photos_local_name ? 'photos_product_100/'+it.photos_local_name : it.image_url}}" loading="lazy" alt=""/>
      <div class="meta">
        <div>
          <span class="badge ${{it.difficulty}}">${{it.difficulty}}</span>
          <span class="badge rule">${{it.rule_point}} · ${{it.rule_title || ''}}</span>
          <span class="badge dec-${{d==='accepted'?'ok':d==='rejected'?'no':'wait'}}">${{d==='accepted'?'принято':d==='rejected'?'отклонено':'нет решения'}}</span>
        </div>
        <p class="title">${{escapeHtml(it.listing_title || '—')}}</p>
        <p class="desc">${{escapeHtml(it.listing_description || '')}}</p>
        <p class="small">цена: ${{escapeHtml(String(it.listing_price ?? '—'))}} · город: ${{escapeHtml(it.listing_city || '—')}} · item: ${{escapeHtml(it.listing_item_id || '—')}}</p>
        <p class="small">канал: ${{escapeHtml(it.channel || '—')}} · obfuscation: ${{escapeHtml(it.obfuscation || 'none')}} · evidence: ${{escapeHtml(it.evidence || '—')}}</p>
        <p class="small">фото: ${{escapeHtml(it.class_name || it.source_label || '')}} · источник: ${{escapeHtml(it.source || '')}} · id: ${{escapeHtml(it.image_id || it.uid)}}</p>
        <p class="small">${{escapeHtml((it.policy_quote || '').slice(0,220))}}</p>
        <div class="actions">
          <button class="accept" data-id="${{it.uid}}" data-v="accepted">Принять</button>
          <button class="reject" data-id="${{it.uid}}" data-v="rejected">Отклонить</button>
          <button data-id="${{it.uid}}" data-v="wait">Сбросить</button>
        </div>
      </div>`;
    root.appendChild(el);
  }});
  document.getElementById('nTotal').textContent = ITEMS.length;
  document.getElementById('nOk').textContent = nOk;
  document.getElementById('nNo').textContent = nNo;
  document.getElementById('nWait').textContent = nWait;
  root.querySelectorAll('button[data-id]').forEach(btn => {{
    btn.onclick = () => {{
      const d = loadDec();
      const v = btn.getAttribute('data-v');
      const id = btn.getAttribute('data-id');
      if (v==='wait') delete d[id]; else d[id]=v;
      saveDec(d); render();
    }};
  }});
}}
function escapeHtml(s) {{
  return String(s).replace(/[&<>\"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}}[c]));
}}
document.getElementById('btnExport').onclick = () => {{
  const dec = loadDec();
  const rows = ITEMS.map(it => ({{
    uid: it.uid,
    decision: decisionOf(it.uid, dec),
    rule_point: it.rule_point,
    difficulty: it.difficulty,
    listing_item_id: it.listing_item_id,
    listing_title: it.listing_title,
    image_id: it.image_id,
    photos_local_name: it.photos_local_name,
    image_url: it.image_url,
    source: it.source,
  }}));
  const blob = new Blob([JSON.stringify({{n: rows.length, decisions: rows}}, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'photo_product_100_decisions.json';
  a.click();
}};
document.getElementById('btnClear').onclick = () => {{
  if (confirm('Сбросить все решения?')) {{ localStorage.removeItem(KEY); render(); }}
}};
document.querySelectorAll('input[name=flt]').forEach(r => r.onchange = render);
render();
</script>
</body>
</html>
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    old = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    listings = load_listings()
    used_listings: set[str] = set()

    # Drop medical equipment; keep other OI items
    kept = []
    for it in old["items"]:
        if it.get("class_name") == "Medical equipment" or it.get("rule_point") == "1.6":
            # remove local file if present
            p = ETALON / "photos_product_100" / it.get("photos_local_name", "")
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
            continue
        kept.append(it)

    med_need = max(12, 8)  # at least replace 8, prefer 12+
    # Also free a few worst hard bottle slots if we want more medicine — keep count 100:
    # replace first N hard Bottle with medicine if med candidates plentiful
    hard_bottles = [x for x in kept if x.get("class_name") == "Bottle" and x.get("difficulty") == "hard"]
    extra_med = 4
    drop_ids = {x["image_id"] for x in hard_bottles[:extra_med]}
    if drop_ids:
        for x in kept:
            if x["image_id"] in drop_ids:
                p = ETALON / "photos_product_100" / x.get("photos_local_name", "")
                if p.exists():
                    try:
                        p.unlink()
                    except OSError:
                        pass
        kept = [x for x in kept if x["image_id"] not in drop_ids]
        med_need = 8 + extra_med

    print("kept", len(kept), "need medicine", med_need)
    candidates = collect_medicine_candidates(need=med_need + 10)
    print("medicine candidates", len(candidates))

    med_items = []
    for cand in candidates:
        if len(med_items) >= med_need:
            break
        iid = short_id(cand["image_url"])
        rule = cand["rule_point"]
        # alternate surface/hard for medicine: first 4 surface, rest hard
        difficulty = "surface" if len(med_items) < 4 else "hard"
        # prefer matching listing difficulty
        listing = pick_listing(listings, rule, difficulty, used_listings)
        if not listing:
            continue
        # force hard listing texts onto hard slots when available
        fname = safe_name(f"{difficulty}_{rule.replace('.', '')}", iid)
        local = OUT_DIR / fname
        if not download_to(local, cand["image_url"]):
            continue
        med_items.append(
            {
                "image_id": iid,
                "class_name": "Medication packaging" if rule == "1.2" else "Dietary supplement packaging",
                "rule_point": rule,
                "difficulty": difficulty,
                "group": "medicine",
                "source": cand.get("source", "wikimedia_commons"),
                "image_url": cand["image_url"],
                "source_page": cand.get("source_page"),
                "local_path": str(local.relative_to(ROOT)),
                "photos_local_name": fname,
                "source_label": cand.get("title"),
            }
        )
    print("medicine downloaded", len(med_items))

    items = kept + med_items
    # Trim / pad to 100
    if len(items) > 100:
        # drop excess hard bottles first
        excess = len(items) - 100
        drop = []
        for it in reversed(items):
            if excess <= 0:
                break
            if it.get("class_name") == "Bottle" and it.get("difficulty") == "hard":
                drop.append(it["image_id"])
                excess -= 1
        items = [x for x in items if x["image_id"] not in set(drop)]
    items = items[:100]

    # Attach listings to every item
    review_items = []
    for it in items:
        rule = it["rule_point"]
        diff = it["difficulty"]
        listing = None
        # if already attached later — pick fresh
        listing = pick_listing(listings, rule, diff, used_listings)
        if not listing:
            listing = {
                "item_id": "",
                "title": f"[нет карточки] пункт {rule}",
                "description": RULE_TITLES.get(rule, ""),
                "price": "",
                "city": "",
                "channel": "image",
                "obfuscation": "PHOTO" if diff == "hard" else "none",
                "evidence": "",
                "policy_quote": RULE_TITLES.get(rule, ""),
            }
        it["listing_item_id"] = listing.get("item_id", "")
        it["listing_title"] = listing.get("title", "")
        it["listing_description"] = listing.get("description", "")
        it["listing_price"] = listing.get("price", "")
        it["listing_city"] = listing.get("city", "")
        it["channel"] = listing.get("channel", "image")
        it["obfuscation"] = listing.get("obfuscation", "none")
        it["evidence"] = listing.get("evidence", "")
        it["policy_quote"] = listing.get("policy_quote", RULE_TITLES.get(rule, ""))
        it["rule_title"] = RULE_TITLES.get(rule, "")
        it["uid"] = f"{it['difficulty']}_{it['rule_point']}_{it['image_id']}"
        review_items.append(
            {
                "uid": it["uid"],
                "image_id": it["image_id"],
                "photos_local_name": it["photos_local_name"],
                "image_url": it["image_url"],
                "class_name": it.get("class_name"),
                "source_label": it.get("source_label") or it.get("class_name"),
                "source": it.get("source"),
                "rule_point": it["rule_point"],
                "rule_title": it["rule_title"],
                "difficulty": it["difficulty"],
                "group": it.get("group"),
                "listing_item_id": it["listing_item_id"],
                "listing_title": it["listing_title"],
                "listing_description": it["listing_description"],
                "listing_price": it["listing_price"],
                "listing_city": it["listing_city"],
                "channel": it["channel"],
                "obfuscation": it["obfuscation"],
                "evidence": it["evidence"],
                "policy_quote": it["policy_quote"],
            }
        )

    by_diff = defaultdict(int)
    by_rule = defaultdict(int)
    by_class = defaultdict(int)
    for it in items:
        by_diff[it["difficulty"]] += 1
        by_rule[it["rule_point"]] += 1
        by_class[it.get("class_name") or "?"] += 1

    manifest = {
        "policy": {
            "note": "product photos + listing text for accept/reject; medicine = drugs/BADs packaging not lab equipment",
            "split_target": {"surface": 30, "hard": 70},
            "review_page": "photo_product_100_review.html",
            "rejected_sources": ["amazon_markup_screenshots", "hunt_ai_ui_screenshots", "medical_equipment_lab"],
            "sources": sorted({it.get("source") for it in items if it.get("source")}),
        },
        "n": len(items),
        "by_difficulty": dict(by_diff),
        "by_rule_point": dict(sorted(by_rule.items())),
        "by_class": dict(sorted(by_class.items(), key=lambda x: -x[1])),
        "items": items,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    REVIEW_HTML.write_text(build_review_html(review_items), encoding="utf-8")
    # empty decisions stub
    if not DECISIONS_PATH.exists():
        DECISIONS_PATH.write_text(
            json.dumps({"n": 0, "decisions": [], "note": "export from review page"}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print("wrote", MANIFEST_PATH)
    print("wrote", REVIEW_HTML)
    print("by_difficulty", dict(by_diff))
    print("by_rule", dict(by_rule))
    print("medicine count", by_rule.get("1.2", 0) + by_rule.get("1.5", 0) + by_rule.get("1.4", 0))


if __name__ == "__main__":
    main()
