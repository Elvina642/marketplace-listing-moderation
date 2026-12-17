# -*- coding: utf-8 -*-
"""HTML for human arbiter on disagree_photo_v2 — memory export, no localStorage."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
POOL = ETALON / "label_photo_100"
OUT = ETALON / "arbiter_disagree_v2.html"

RULES = [
    "1.2",
    "1.3",
    "1.4",
    "1.5",
    "2.1",
    "2.2",
    "2.3",
    "2.5",
    "3.3",
    "4.2",
    "4.5",
    "4.6",
    "9.1",
    "9.2",
]


def rel_img(image_path: str) -> str:
    p = (image_path or "").replace("\\", "/").strip()
    prefix = "data/etalon_violations_500/"
    if p.startswith(prefix):
        return p[len(prefix) :]
    return p


def main() -> None:
    docs = {d["item_id"]: d for d in json.loads((POOL / "photo_100.json").read_text(encoding="utf-8"))}
    df = pd.read_csv(POOL / "disagree_photo_v2.csv")
    items = []
    missing = []
    for i, r in enumerate(df.itertuples(index=False), start=1):
        d = docs.get(r.item_id)
        if not d:
            missing.append(r.item_id)
            continue
        img = rel_img(d.get("image_path") or "")
        items.append(
            {
                "n": i,
                "item_id": r.item_id,
                "slot": int(d.get("slot") or 0),
                "title": d.get("title") or "",
                "description": d.get("description") or "",
                "price": d.get("price") or "",
                "difficulty": d.get("difficulty") or "",
                "modality": d.get("modality") or "",
                "channel": d.get("channel") or "",
                "evidence": d.get("evidence") or "",
                "etalon_rule": d.get("rule_point") or "",
                "image": img,
                "A_status": getattr(r, "A_status", "") or "",
                "B_status": getattr(r, "B_status", "") or "",
                "A_rule": getattr(r, "A_rule", "") or "",
                "B_rule": getattr(r, "B_rule", "") or "",
            }
        )

    items_js = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    rules_js = json.dumps(RULES, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8"/>
<title>Арбитр · disagree v2 ({len(items)})</title>
<style>
:root {{ --bg:#f3f1ec; --card:#fff; --line:#d8d4cc; --a:#1f4b7a; --b:#6b3a1f; --ok:#1a6b4a; --wait:#8a4b12; }}
* {{ box-sizing:border-box }}
body {{ margin:0; font-family:Segoe UI,system-ui,sans-serif; background:var(--bg); color:#1a1a1a }}
header {{ position:sticky; top:0; z-index:10; background:#fff; border-bottom:1px solid var(--line); padding:.7rem 1rem }}
h1 {{ margin:0; font-size:1.05rem }}
.sub {{ margin:.25rem 0 0; color:#555; font-size:.86rem; max-width:980px }}
.stats {{ display:flex; gap:1rem; flex-wrap:wrap; margin-top:.4rem; font-size:.9rem }}
.toolbar {{ display:flex; gap:.45rem; flex-wrap:wrap; margin-top:.5rem }}
button {{ cursor:pointer; border:1px solid #ccc; background:#fff; border-radius:6px; padding:.38rem .7rem; font:inherit }}
button.primary {{ background:#111; color:#fff; border-color:#111 }}
button.takeA {{ border-color:#9bb7d6; color:var(--a) }}
button.takeB {{ border-color:#d2b39a; color:var(--b) }}
main {{ max-width:1040px; margin:0 auto; padding:1rem }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:1rem; margin-bottom:.85rem; display:grid; grid-template-columns:220px 1fr; gap:1rem }}
.card.done {{ border-color:#1a6b4a88 }}
.ph {{ background:#eceae6; border-radius:8px; min-height:220px; display:flex; align-items:center; justify-content:center; overflow:hidden; color:#777; font-size:.85rem; text-align:center; padding:.4rem }}
.ph img {{ width:100%; height:220px; object-fit:contain; display:block; background:#eee }}
.badge {{ display:inline-block; padding:.1rem .4rem; border-radius:4px; font-size:.72rem; font-weight:650; margin-right:.25rem; margin-bottom:.2rem }}
.badge.hard {{ background:#fff0df; color:var(--wait) }}
.badge.surface {{ background:#e8f2ea; color:#2a5 }}
.badge.mod {{ background:#eef; color:#334 }}
.badge.wait {{ background:#fde8e8; color:#7a1f1f }}
.badge.ok {{ background:#e7f5ee; color:var(--ok) }}
.title {{ margin:.3rem 0 0; font-size:1.05rem; font-weight:650 }}
.desc {{ margin:.35rem 0 0; white-space:pre-wrap; line-height:1.35 }}
.meta {{ color:#555; font-size:.82rem; margin-top:.3rem }}
.models {{ display:grid; grid-template-columns:1fr 1fr; gap:.5rem; margin-top:.55rem }}
.boxA, .boxB {{ border:1px solid var(--line); border-radius:8px; padding:.45rem .55rem; font-size:.88rem }}
.boxA {{ border-color:#b7cce4; background:#f5f9fd }}
.boxB {{ border-color:#e2cbb8; background:#fdf8f4 }}
.boxA b {{ color:var(--a) }} .boxB b {{ color:var(--b) }}
.need {{ margin-top:.45rem; padding:.4rem .5rem; background:#fff8ef; border:1px solid #edd7b5; border-radius:6px; font-size:.86rem; color:#5a3a10 }}
.row {{ display:flex; gap:.4rem; flex-wrap:wrap; align-items:center; margin-top:.55rem }}
select, input[type=text] {{ padding:.4rem .5rem; border:1px solid #ccc; border-radius:6px; font:inherit }}
.toast {{ position:fixed; right:1rem; bottom:1rem; background:#111; color:#fff; padding:.55rem .85rem; border-radius:8px; display:none; z-index:20 }}
@media (max-width:760px) {{ .card,.models {{ grid-template-columns:1fr }} }}
</style>
</head>
<body>
<header>
  <h1>Арбитр · расхождения v2 ({len(items)})</h1>
  <p class="sub">Смотри фото + текст. A = Gemini, B = Qwen. Поставь свой <b>label_status</b> и <b>rule_point</b> (спека v2). «Скачать JSON» — все ответы вкладки.</p>
  <div class="stats">
    <span>Всего: <b id="nTotal">0</b></span>
    <span>Решено: <b id="nDone">0</b></span>
    <span>Осталось: <b id="nLeft">0</b></span>
  </div>
  <div class="toolbar">
    <button class="primary" id="btnExport">Скачать arbiter_gold_v2.json</button>
    <button id="btnTodo">Только нерешённые</button>
    <button id="btnAll">Все</button>
  </div>
</header>
<main id="list"></main>
<div class="toast" id="toast"></div>
<script>
const ITEMS = {items_js};
const RULES = {rules_js};
const GOLD = {{}}; // item_id -> {{label_status, rule_point}}
let onlyTodo = false;

function esc(s) {{
  return String(s??'').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}
function toast(msg) {{
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => {{ t.style.display = 'none'; }}, 1600);
}}
function ruleOptions(sel) {{
  const cur = sel || '';
  let h = '<option value=\"\">—</option>';
  RULES.forEach(r => {{
    h += `<option value="${{r}}" ${{r===cur?'selected':''}}>${{r}}</option>`;
  }});
  return h;
}}
function saveFromCard(card) {{
  const id = card.getAttribute('data-id');
  const st = card.querySelector('select[data-status]').value;
  const rp = card.querySelector('select[data-rule]').value;
  if (!st) {{ delete GOLD[id]; return; }}
  GOLD[id] = {{ label_status: st, rule_point: (st==='ok'||st==='unknown') ? '' : rp }};
}}
function render() {{
  const root = document.getElementById('list');
  root.innerHTML = '';
  let nDone = 0;
  ITEMS.forEach(it => {{
    const g = GOLD[it.item_id];
    if (g) nDone++;
    if (onlyTodo && g) return;
    const done = !!g;
    const card = document.createElement('article');
    card.className = 'card' + (done ? ' done' : '');
    card.setAttribute('data-id', it.item_id);
    const img = it.image
      ? `<img src="${{esc(it.image)}}" alt="" loading="lazy" onerror="this.parentNode.textContent='фото не открылось'"/>`
      : 'нет фото';
    const st = g ? g.label_status : '';
    const rp = g ? g.rule_point : '';
    card.innerHTML = `
      <div class="ph">${{img}}</div>
      <div>
        <div>
          <span class="badge">#${{it.n}} · slot ${{it.slot}}</span>
          <span class="badge ${{it.difficulty==='hard'?'hard':'surface'}}">${{esc(it.difficulty)}}</span>
          <span class="badge mod">${{esc(it.modality)}} · ${{esc(it.channel||'')}}</span>
          <span class="badge ${{done?'ok':'wait'}}">${{done?'решено':'нужно решить'}}</span>
        </div>
        <p class="title">${{esc(it.title)}}</p>
        <p class="desc">${{esc(it.description)}}</p>
        <p class="meta">${{esc(it.item_id)}} · price: ${{esc(it.price)}} · evidence: ${{esc(it.evidence||'—')}} · etalon: ${{esc(it.etalon_rule||'—')}}</p>
        <div class="models">
          <div class="boxA"><b>A Gemini</b><br/>${{esc(it.A_status)}} · ${{esc(it.A_rule||'—')}}</div>
          <div class="boxB"><b>B Qwen</b><br/>${{esc(it.B_status)}} · ${{esc(it.B_rule||'—')}}</div>
        </div>
        <div class="need">Твоё решение (v2): status + rule_point. При ok/unknown пункт пустой. Сувенир/макет/реквизит/коллекция при запрете → dispute.</div>
        <div class="row">
          <label>status
            <select data-status>
              <option value=\"\">—</option>
              <option value=\"violation\" ${{st==='violation'?'selected':''}}>violation</option>
              <option value=\"ok\" ${{st==='ok'?'selected':''}}>ok</option>
              <option value=\"dispute\" ${{st==='dispute'?'selected':''}}>dispute</option>
              <option value=\"unknown\" ${{st==='unknown'?'selected':''}}>unknown</option>
            </select>
          </label>
          <label>rule_point
            <select data-rule>${{ruleOptions(rp)}}</select>
          </label>
          <button class="takeA" type="button" data-take="A">как A</button>
          <button class="takeB" type="button" data-take="B">как B</button>
          <button type="button" data-save="1">OK</button>
        </div>
      </div>`;
    root.appendChild(card);
  }});
  document.getElementById('nTotal').textContent = ITEMS.length;
  document.getElementById('nDone').textContent = nDone;
  document.getElementById('nLeft').textContent = ITEMS.length - nDone;

  root.querySelectorAll('button[data-save]').forEach(btn => {{
    btn.onclick = (ev) => {{
      ev.preventDefault();
      const card = btn.closest('.card');
      saveFromCard(card);
      toast('сохранено');
      render();
    }};
  }});
  root.querySelectorAll('button[data-take]').forEach(btn => {{
    btn.onclick = (ev) => {{
      ev.preventDefault();
      const who = btn.getAttribute('data-take');
      const card = btn.closest('.card');
      const id = card.getAttribute('data-id');
      const it = ITEMS.find(x => x.item_id === id);
      const st = who === 'A' ? it.A_status : it.B_status;
      const rp = who === 'A' ? it.A_rule : it.B_rule;
      card.querySelector('select[data-status]').value = st || '';
      card.querySelector('select[data-rule]').value = rp || '';
      saveFromCard(card);
      toast('взято ' + who);
      render();
    }};
  }});
}}

document.getElementById('btnExport').onclick = () => {{
  document.querySelectorAll('.card').forEach(saveFromCard);
  const rows = ITEMS.map(it => {{
    const g = GOLD[it.item_id] || null;
    return {{
      item_id: it.item_id,
      slot: it.slot,
      title: it.title,
      difficulty: it.difficulty,
      modality: it.modality,
      A_status: it.A_status,
      B_status: it.B_status,
      A_rule: it.A_rule,
      B_rule: it.B_rule,
      etalon_rule: it.etalon_rule,
      label_status: g ? g.label_status : null,
      rule_point: g ? g.rule_point : null,
    }};
  }});
  const done = rows.filter(r => r.label_status).length;
  const blob = new Blob([JSON.stringify({{n: rows.length, labeled: done, spec: 'v2', source: 'disagree_photo_v2', items: rows}}, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'arbiter_gold_v2.json';
  a.click();
  toast('скачан · размечено ' + done + '/' + rows.length);
}};
document.getElementById('btnTodo').onclick = () => {{ onlyTodo = true; render(); }};
document.getElementById('btnAll').onclick = () => {{ onlyTodo = false; render(); }};
render();
</script>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    print("wrote", OUT, "n=", len(items))
    if missing:
        print("missing docs", missing)


if __name__ == "__main__":
    main()
