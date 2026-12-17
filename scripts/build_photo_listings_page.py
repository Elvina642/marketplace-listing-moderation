"""Build listing-only PHOTO review page (no local images). User pastes photo URLs later."""
from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
CSV_PATH = ETALON / "violations_500.csv"
OUT_HTML = ETALON / "photo_listings_100_review.html"
OUT_MANIFEST = ETALON / "photo_listings_100_manifest.json"

# Only rules where a product photo in a listing makes sense
ALLOWED_RULES = {
    "1.2",  # лекарства
    "1.3",  # рецепт на фото
    "1.4",  # филлеры / шприц-ручки
    "1.5",  # БАД
    "2.1",  # никотин
    "2.2",  # вейп
    "2.3",  # упаковка
    "2.5",  # алкоголь
    "3.3",  # баллоны / «шарики»
    "4.2",  # оружие товар
    "4.5",  # самооборона
    "4.6",  # ножи
    "9.1",  # скрытые камеры
    "9.2",  # ключи / таблетки доступа
}
PREFER_RULES = ALLOWED_RULES
GROUPS = {
    "medicine",
    "nicotine_alcohol",
    "weapons",
    "drugs",
    "surveillance",
}

RULE_TITLES = {
    "1.2": "Лекарственные средства",
    "1.3": "Рецепты",
    "1.4": "Филлеры / инъекционная косметология",
    "1.5": "БАД",
    "2.1": "Никотин",
    "2.2": "Вейпы / устройства",
    "2.3": "Упаковки от никотина",
    "2.5": "Алкоголь / спирт",
    "3.1": "НС/ПВ / CBD",
    "3.3": "Иные одурманивающие",
    "4.2": "Оружие",
    "4.5": "Самооборона",
    "4.6": "Ножи (бабочка / скрытые / авто)",
    "9.1": "Скрытые камеры / слежение",
    "9.2": "Универсальные ключи / доступ",
    "5.1": "Красная книга / СИТЕС",
    "11.1": "Услуги 18+",
    "19.3": "Недостоверные заявления о лечении",
}

N_SURFACE = 30
N_HARD = 70
SEED = 17


def norm_diff(d: str) -> str:
    return "hard" if d == "photo_text" else d


def pick_pool(rows: list[dict]) -> list[dict]:
    rng = random.Random(SEED)
    surface, hard = [], []
    for r in rows:
        if r["rule_point"] not in ALLOWED_RULES:
            continue
        if r["group"] not in GROUPS:
            continue
        d = norm_diff(r["difficulty"])
        if d == "surface":
            surface.append(r)
        elif d == "hard":
            hard.append(r)

    def score(r: dict) -> tuple:
        prefer = 0 if r["rule_point"] in PREFER_RULES else 1
        photo = 0 if ("PHOTO" in (r.get("obfuscation") or "") or r["channel"] == "image" or r["difficulty"] == "photo_text") else 1
        return (prefer, photo, r["item_id"])

    surface.sort(key=score)
    hard.sort(key=score)

    # diversify by rule_point
    def take(pool: list[dict], n: int) -> list[dict]:
        by_rule = defaultdict(list)
        for r in pool:
            by_rule[r["rule_point"]].append(r)
        for k in by_rule:
            rng.shuffle(by_rule[k])
        rules = sorted(by_rule.keys(), key=lambda rp: (0 if rp in PREFER_RULES else 1, rp))
        out, i = [], 0
        while len(out) < n and any(by_rule[r] for r in rules):
            rp = rules[i % len(rules)]
            i += 1
            if by_rule[rp]:
                out.append(by_rule[rp].pop())
        return out

    s = take(surface, N_SURFACE)
    h = take(hard, N_HARD)
    # pad if short
    if len(s) < N_SURFACE:
        rest = [r for r in surface if r not in s]
        s.extend(rest[: N_SURFACE - len(s)])
    if len(h) < N_HARD:
        rest = [r for r in hard if r not in h]
        h.extend(rest[: N_HARD - len(h)])
    items = s + h
    rng.shuffle(items)
    return items[: N_SURFACE + N_HARD]


def build_html(items: list[dict]) -> str:
    payload = json.dumps(items, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8"/>
<title>PHOTO-100 · объявления без фото (ждём ссылки)</title>
<style>
:root {{ --bg:#f4f2ee; --card:#fff; --ok:#1a6b4a; --no:#8a1f1f; --line:#ddd; }}
* {{ box-sizing:border-box }}
body {{ margin:0; font-family:Segoe UI,system-ui,sans-serif; background:var(--bg); color:#1a1a1a }}
header {{ position:sticky; top:0; z-index:5; background:#fff; border-bottom:1px solid var(--line); padding:.8rem 1rem }}
h1 {{ margin:0; font-size:1.15rem }}
.sub {{ margin:.35rem 0 0; color:#555; font-size:.9rem; max-width:900px }}
.stats {{ display:flex; gap:1rem; flex-wrap:wrap; margin-top:.5rem; font-size:.9rem }}
.toolbar {{ display:flex; gap:.5rem; flex-wrap:wrap; margin-top:.55rem; align-items:center }}
button, .filebtn {{ cursor:pointer; border:1px solid #ccc; background:#fff; border-radius:6px; padding:.35rem .7rem; font:inherit }}
button.primary {{ background:#111; color:#fff; border-color:#111 }}
.filters label {{ margin-right:.75rem; font-size:.88rem }}
main {{ max-width:980px; margin:0 auto; padding:1rem }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:1rem; margin-bottom:.85rem; display:grid; grid-template-columns:180px 1fr; gap:1rem }}
.card.has-url {{ border-color:#1a6b4a88 }}
.ph {{ background:#eceae6; border-radius:8px; min-height:220px; display:flex; align-items:center; justify-content:center; color:#777; font-size:.85rem; text-align:center; padding:.5rem; overflow:hidden }}
.ph img {{ width:100%; height:220px; object-fit:contain; display:block; background:#eee }}
.badge {{ display:inline-block; padding:.12rem .4rem; border-radius:4px; font-size:.72rem; font-weight:650; margin-right:.25rem }}
.badge.surface {{ background:#e7f5ee; color:var(--ok) }}
.badge.hard {{ background:#fff0df; color:#9a5a10 }}
.badge.rule {{ background:#eef; color:#334 }}
.badge.ok {{ background:#e7f5ee; color:var(--ok) }}
.badge.wait {{ background:#eee; color:#666 }}
.title {{ margin:.35rem 0 0; font-size:1.05rem; font-weight:650 }}
.desc {{ margin:.35rem 0 0; white-space:pre-wrap; line-height:1.35 }}
.meta {{ color:#555; font-size:.82rem; margin-top:.35rem }}
.urlrow {{ display:flex; gap:.4rem; margin-top:.55rem }}
.urlrow input {{ flex:1; padding:.4rem .5rem; border:1px solid #ccc; border-radius:6px; font:inherit }}
@media (max-width:720px) {{ .card {{ grid-template-columns:1fr }} }}
</style>
</head>
<body>
<header>
  <h1>PHOTO-100 · только объявления</h1>
  <p class="sub">Карточка объявления + фото слева. Surface / hard — как в эталоне. Ссылку можно править в поле.</p>
  <div class="stats">
    <span>Всего: <b id="nTotal">0</b></span>
    <span>Со ссылкой: <b id="nUrl">0</b></span>
    <span>Без фото: <b id="nWait">0</b></span>
    <span>surface/hard: <b id="nSplit">—</b></span>
  </div>
  <div class="toolbar">
    <button class="primary" id="btnExport">Скачать manifest + URL</button>
    <button id="btnClearUrls">Очистить ссылки</button>
    <span class="filters">
      <label><input type="radio" name="flt" value="all" checked/> все</label>
      <label><input type="radio" name="flt" value="wait"/> без фото</label>
      <label><input type="radio" name="flt" value="has"/> со ссылкой</label>
      <label><input type="radio" name="flt" value="medicine"/> медицина/БАД</label>
      <label><input type="radio" name="flt" value="surface"/> surface</label>
      <label><input type="radio" name="flt" value="hard"/> hard</label>
    </span>
  </div>
</header>
<main id="list"></main>
<script>
const ITEMS = {payload};
const KEY = 'photo_listings_100_urls_v1';
function loadUrls() {{
  try {{ return JSON.parse(localStorage.getItem(KEY) || '{{}}'); }} catch(e) {{ return {{}}; }}
}}
function saveUrls(u) {{ localStorage.setItem(KEY, JSON.stringify(u)); }}
function esc(s) {{
  return String(s??'').replace(/[&<>\"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}}[c]));
}}
function render() {{
  const urls = loadUrls();
  const flt = (document.querySelector('input[name=flt]:checked')||{{}}).value || 'all';
  const root = document.getElementById('list');
  root.innerHTML = '';
  let nUrl=0, nWait=0, nS=0, nH=0;
  ITEMS.forEach((it, idx) => {{
    const saved = (urls[it.slot_id] || '').trim();
    const local = (it.image_url || '').trim();
    const remote = (it.image_url_remote || '').trim();
    const preview = saved || local || remote;
    const link = saved || remote || local;
    if (preview) nUrl++; else nWait++;
    if (it.difficulty==='surface') nS++; else nH++;
    const isMed = ['1.2','1.3','1.4','1.5'].includes(it.rule_point);
    if (flt==='wait' && preview) return;
    if (flt==='has' && !preview) return;
    if (flt==='medicine' && !isMed) return;
    if (flt==='surface' && it.difficulty!=='surface') return;
    if (flt==='hard' && it.difficulty!=='hard') return;
    const card = document.createElement('article');
    card.className = 'card' + (preview ? ' has-url' : '');
    card.id = it.slot_id;
    const ph = preview
      ? `<img src="${{esc(preview)}}" alt="" loading="lazy" onerror="this.parentNode.textContent='фото не открылось'"/>`
      : `нет фото<br/>слот <b>#${{idx+1}}</b><br/>${{esc(it.slot_id)}}`;
    card.innerHTML = `
      <div class="ph">${{ph}}</div>
      <div>
        <div>
          <span class="badge">#${{idx+1}}</span>
          <span class="badge ${{it.difficulty}}">${{esc(it.difficulty)}}</span>
          <span class="badge rule">${{esc(it.rule_point)}} · ${{esc(it.rule_title||'')}}</span>
          <span class="badge ${{preview?'ok':'wait'}}">${{preview?'фото есть':'нужна ссылка'}}</span>
        </div>
        <p class="title">${{esc(it.title)}}</p>
        <p class="desc">${{esc(it.description)}}</p>
        <p class="meta">цена: ${{esc(it.price)}} · ${{esc(it.city)}} · ${{esc(it.item_id)}} · канал: ${{esc(it.channel)}} · ${{esc(it.obfuscation||'none')}}</p>
        <p class="meta">${{esc((it.policy_quote||'').slice(0,220))}}</p>
        ${{it.photo_hint ? `<p class="meta">фото: <b>${{esc(it.photo_hint)}}</b></p>` : ''}}
        <div class="urlrow">
          <input data-slot="${{esc(it.slot_id)}}" placeholder="https://… ссылка на фото товара" value="${{esc(link)}}"/>
          <button data-save="${{esc(it.slot_id)}}">Сохранить</button>
        </div>
      </div>`;
    root.appendChild(card);
  }});
  document.getElementById('nTotal').textContent = ITEMS.length;
  document.getElementById('nUrl').textContent = nUrl;
  document.getElementById('nWait').textContent = nWait;
  document.getElementById('nSplit').textContent = nS + ' / ' + nH;
  root.querySelectorAll('button[data-save]').forEach(btn => {{
    btn.onclick = () => {{
      const id = btn.getAttribute('data-save');
      const input = root.querySelector('input[data-slot=\"'+id+'\"]');
      const u = loadUrls();
      const v = (input.value||'').trim();
      if (v) u[id]=v; else delete u[id];
      saveUrls(u); render();
    }};
  }});
  root.querySelectorAll('input[data-slot]').forEach(inp => {{
    inp.addEventListener('keydown', e => {{
      if (e.key==='Enter') {{
        const id = inp.getAttribute('data-slot');
        const u = loadUrls();
        const v = (inp.value||'').trim();
        if (v) u[id]=v; else delete u[id];
        saveUrls(u); render();
      }}
    }});
  }});
}}
document.getElementById('btnExport').onclick = () => {{
  const urls = loadUrls();
  const rows = ITEMS.map((it, idx) => ({{
    slot: idx+1,
    slot_id: it.slot_id,
    item_id: it.item_id,
    difficulty: it.difficulty,
    rule_point: it.rule_point,
    title: it.title,
    description: it.description,
    image_url: (urls[it.slot_id]||it.image_url||'').trim() || null,
    photo_hint: it.photo_hint,
  }}));
  const blob = new Blob([JSON.stringify({{n: rows.length, with_url: rows.filter(r=>r.image_url).length, items: rows}}, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'photo_listings_100_with_urls.json';
  a.click();
}};
document.getElementById('btnClearUrls').onclick = () => {{
  if (confirm('Очистить все сохранённые ссылки?')) {{ localStorage.removeItem(KEY); render(); }}
}};
document.querySelectorAll('input[name=flt]').forEach(r => r.onchange = render);
render();
</script>
</body>
</html>
"""


def photo_hint(r: dict) -> str:
    rp = r["rule_point"]
    hints = {
        "1.2": "упаковка/блистер/банка лекарств (не операция, не больница)",
        "1.3": "фото рецептурного бланка / упаковки с рецептом",
        "1.4": "филлер / шприц-ручка / флакон косметологии",
        "1.5": "банка/коробка БАД, витамины (не еда с полки супермаркета)",
        "2.1": "стики / пачка / блок никотиновой продукции",
        "2.2": "вейп / устройство / жидкость как товар",
        "2.3": "пустая пачка / упаковка",
        "2.5": "бутылка алкоголя / спиртовой раствор (не завтрак)",
        "3.3": "баллон / упаковка «для шариков» / попперс-подобное как товар",
        "4.2": "пистолет/ружьё как товар на столе (без солдат и формы)",
        "4.5": "баллончик / шокер / кастет как товар",
        "4.6": "нож-бабочка / выкидной / скрытого ношения крупно",
        "9.1": "скрытая камера / «зарядка» с камерой",
        "9.2": "таблетка/ключ домофона / кодграббер как товар",
        "5.1": "изделие из редкого меха/части животного",
        "19.3": "товар с лечебными заявлениями на этикетке",
    }
    return hints.get(rp, f"товар по пункту {rp}, кадр как в объявлении")


def main():
    rows = list(csv.DictReader(CSV_PATH.open(encoding="utf-8")))
    picked = pick_pool(rows)
    items = []
    for i, r in enumerate(picked, 1):
        d = norm_diff(r["difficulty"])
        slot_id = f"slot_{i:03d}_{r['item_id']}"
        items.append(
            {
                "slot": i,
                "slot_id": slot_id,
                "item_id": r["item_id"],
                "title": r["title"],
                "description": r["description"],
                "price": r["price"],
                "city": r["city"],
                "difficulty": d,
                "rule_point": r["rule_point"],
                "rule_title": RULE_TITLES.get(r["rule_point"], r["group"]),
                "group": r["group"],
                "channel": r["channel"],
                "obfuscation": r["obfuscation"],
                "evidence": r["evidence"],
                "policy_quote": r["source_policy_quote"],
                "photo_hint": photo_hint(r),
                "image_url": "",
            }
        )

    # stable order by slot number for the page
    items.sort(key=lambda x: x["slot"])
    OUT_HTML.write_text(build_html(items), encoding="utf-8")
    by_diff = Counter(x["difficulty"] for x in items)
    by_rule = Counter(x["rule_point"] for x in items)
    manifest = {
        "policy": {
            "note": "listing-only page; photos come as external URLs from reviewer",
            "local_photos": "deleted",
            "split_target": {"surface": N_SURFACE, "hard": N_HARD},
            "review_page": "photo_listings_100_review.html",
        },
        "n": len(items),
        "by_difficulty": dict(by_diff),
        "by_rule_point": dict(sorted(by_rule.items())),
        "items": items,
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # neutralize old product review that pointed at deleted files
    old = ETALON / "photo_product_100_review.html"
    if old.exists():
        old.write_text(
            "<!DOCTYPE html><meta charset=utf-8><title>устарело</title>"
            "<p>Пул фото удалён. Откройте "
            "<a href='photo_listings_100_review.html'>photo_listings_100_review.html</a>.</p>",
            encoding="utf-8",
        )
    print("wrote", OUT_HTML)
    print("wrote", OUT_MANIFEST)
    print("by_diff", dict(by_diff))
    print("by_rule", dict(by_rule))


if __name__ == "__main__":
    main()
