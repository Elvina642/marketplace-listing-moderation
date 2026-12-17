# -*- coding: utf-8 -*-
"""Build hard-only photo review HTML: memory store + export, no localStorage required."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
OUT = ETALON / "hard_review.html"


def need_photo(it: dict) -> str:
    ch = (it.get("channel") or "").strip()
    ev = (it.get("evidence") or "").strip()
    if ch == "image" and ev:
        return f"НА ФОТО ДОЛЖНО БЫТЬ: {ev}"
    tip = (it.get("photo_hint") or "").strip()
    if tip:
        return tip
    return "Безобидная обложка по заголовку (стоп в тексте)."


def main() -> None:
    man = json.loads(MAN.read_text(encoding="utf-8"))
    hard = [it for it in man["items"] if it.get("difficulty") == "hard"]
    hard.sort(key=lambda x: int(x["slot"]))
    payload = []
    for it in hard:
        payload.append(
            {
                "slot": int(it["slot"]),
                "slot_id": it["slot_id"],
                "item_id": it["item_id"],
                "title": it.get("title") or "",
                "description": it.get("description") or "",
                "rule_point": it.get("rule_point") or "",
                "rule_title": it.get("rule_title") or "",
                "channel": it.get("channel") or "",
                "obfuscation": it.get("obfuscation") or "",
                "evidence": it.get("evidence") or "",
                "need_photo": need_photo(it),
                "image_url": (it.get("image_url") or "").strip(),
                "image_url_remote": (it.get("image_url_remote") or "").strip(),
            }
        )

    items_js = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8"/>
<title>HARD · замена фото ({len(payload)})</title>
<style>
:root {{ --bg:#f4f2ee; --card:#fff; --ok:#1a6b4a; --wait:#9a5a10; --line:#ddd; --need:#7a1f1f; }}
* {{ box-sizing:border-box }}
body {{ margin:0; font-family:Segoe UI,system-ui,sans-serif; background:var(--bg); color:#1a1a1a }}
header {{ position:sticky; top:0; z-index:10; background:#fff; border-bottom:1px solid var(--line); padding:.75rem 1rem }}
h1 {{ margin:0; font-size:1.1rem }}
.sub {{ margin:.3rem 0 0; color:#555; font-size:.88rem; max-width:980px }}
.stats {{ display:flex; gap:1rem; flex-wrap:wrap; margin-top:.45rem; font-size:.9rem }}
.toolbar {{ display:flex; gap:.5rem; flex-wrap:wrap; margin-top:.55rem; align-items:center }}
button {{ cursor:pointer; border:1px solid #ccc; background:#fff; border-radius:6px; padding:.4rem .75rem; font:inherit }}
button.primary {{ background:#111; color:#fff; border-color:#111 }}
button.okbtn {{ background:#1a6b4a; color:#fff; border-color:#1a6b4a }}
main {{ max-width:1000px; margin:0 auto; padding:1rem }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:1rem; margin-bottom:.85rem; display:grid; grid-template-columns:200px 1fr; gap:1rem }}
.card.done {{ border-color:#1a6b4a88 }}
.ph {{ background:#eceae6; border-radius:8px; min-height:200px; display:flex; align-items:center; justify-content:center; color:#777; font-size:.85rem; text-align:center; padding:.4rem; overflow:hidden }}
.ph img {{ width:100%; height:200px; object-fit:contain; display:block; background:#eee }}
.badge {{ display:inline-block; padding:.12rem .4rem; border-radius:4px; font-size:.72rem; font-weight:650; margin-right:.25rem }}
.badge.hard {{ background:#fff0df; color:var(--wait) }}
.badge.rule {{ background:#eef; color:#334 }}
.badge.ch {{ background:#e8eef8; color:#234 }}
.badge.ok {{ background:#e7f5ee; color:var(--ok) }}
.badge.wait {{ background:#fde8e8; color:var(--need) }}
.title {{ margin:.35rem 0 0; font-size:1.05rem; font-weight:650 }}
.desc {{ margin:.35rem 0 0; white-space:pre-wrap; line-height:1.35 }}
.meta {{ color:#555; font-size:.82rem; margin-top:.3rem }}
.need {{ margin-top:.4rem; padding:.45rem .55rem; background:#fff5f5; border:1px solid #f0c2c2; border-radius:6px; color:var(--need); font-size:.9rem; font-weight:600 }}
.urlrow {{ display:flex; gap:.4rem; margin-top:.55rem }}
.urlrow input {{ flex:1; padding:.45rem .55rem; border:1px solid #ccc; border-radius:6px; font:inherit }}
.toast {{ position:fixed; right:1rem; bottom:1rem; background:#111; color:#fff; padding:.6rem .9rem; border-radius:8px; display:none; z-index:20 }}
@media (max-width:720px) {{ .card {{ grid-template-columns:1fr }} }}
</style>
</head>
<body>
<header>
  <h1>HARD · замена фото ({len(payload)} слотов)</h1>
  <p class="sub">Вставь https-ссылку → Enter или «OK». Кнопка «Скачать JSON» забирает все поля сразу (localStorage не нужен). Потом кинь JSON в чат.</p>
  <div class="stats">
    <span>Hard: <b id="nTotal">0</b></span>
    <span>С новой ссылкой: <b id="nNew">0</b></span>
    <span>channel=image: <b id="nImg">0</b></span>
  </div>
  <div class="toolbar">
    <button class="primary" id="btnExport">Скачать hard_urls.json</button>
    <button id="btnOnlyImage">Только channel=image</button>
    <button id="btnAll">Все hard</button>
    <button id="btnClear">Очистить новые ссылки</button>
  </div>
</header>
<main id="list"></main>
<div class="toast" id="toast"></div>
<script>
const ITEMS = {items_js};
const NEW = {{}}; // slot_id -> url (в памяти вкладки)
let onlyImage = false;

function esc(s) {{
  return String(s??'').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}
function toast(msg) {{
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => {{ t.style.display = 'none'; }}, 1600);
}}
function previewUrl(it) {{
  return (NEW[it.slot_id] || it.image_url_remote || it.image_url || '').trim();
}}
function render() {{
  const root = document.getElementById('list');
  root.innerHTML = '';
  let nNew = 0, nImg = 0;
  ITEMS.forEach(it => {{
    if (it.channel === 'image') nImg++;
    if (NEW[it.slot_id]) nNew++;
    if (onlyImage && it.channel !== 'image') return;
    const link = previewUrl(it);
    const hasNew = !!NEW[it.slot_id];
    const card = document.createElement('article');
    card.className = 'card' + (hasNew ? ' done' : '');
    card.id = it.slot_id;
    const ph = link
      ? `<img src="${{esc(link)}}" alt="" loading="lazy" onerror="this.parentNode.textContent='не открылось'"/>`
      : `нет фото<br/>#${{it.slot}}`;
    card.innerHTML = `
      <div class="ph">${{ph}}</div>
      <div>
        <div>
          <span class="badge">#${{it.slot}}</span>
          <span class="badge hard">hard</span>
          <span class="badge rule">${{esc(it.rule_point)}} · ${{esc(it.rule_title)}}</span>
          <span class="badge ch">${{esc(it.channel)}} · ${{esc(it.obfuscation||'none')}}</span>
          <span class="badge ${{hasNew?'ok':'wait'}}">${{hasNew?'новая ссылка':'нужна ссылка'}}</span>
        </div>
        <p class="title">${{esc(it.title)}}</p>
        <p class="desc">${{esc(it.description)}}</p>
        <p class="meta">${{esc(it.item_id)}} · evidence: ${{esc(it.evidence||'—')}}</p>
        <div class="need">${{esc(it.need_photo)}}</div>
        <div class="urlrow">
          <input data-slot="${{esc(it.slot_id)}}" placeholder="https://… вставь ссылку на НУЖНОЕ фото" value="${{esc(NEW[it.slot_id]||'')}}"/>
          <button class="okbtn" data-save="${{esc(it.slot_id)}}">OK</button>
        </div>
      </div>`;
    root.appendChild(card);
  }});
  document.getElementById('nTotal').textContent = ITEMS.length;
  document.getElementById('nNew').textContent = nNew;
  document.getElementById('nImg').textContent = nImg;

  root.querySelectorAll('button[data-save]').forEach(btn => {{
    btn.onclick = (ev) => {{
      ev.preventDefault();
      const id = btn.getAttribute('data-save');
      const input = root.querySelector('input[data-slot="'+id+'"]');
      const v = (input.value||'').trim();
      if (v) NEW[id] = v; else delete NEW[id];
      toast(v ? 'сохранено в памяти #' + id : 'очищено');
      render();
    }};
  }});
  root.querySelectorAll('input[data-slot]').forEach(inp => {{
    inp.addEventListener('keydown', e => {{
      if (e.key === 'Enter') {{
        e.preventDefault();
        const id = inp.getAttribute('data-slot');
        const v = (inp.value||'').trim();
        if (v) NEW[id] = v; else delete NEW[id];
        toast(v ? 'Enter OK' : 'очищено');
        render();
      }}
    }});
  }});
}}

document.getElementById('btnExport').onclick = () => {{
  // снять текущие значения из DOM
  document.querySelectorAll('input[data-slot]').forEach(inp => {{
    const id = inp.getAttribute('data-slot');
    const v = (inp.value||'').trim();
    if (v) NEW[id] = v; else delete NEW[id];
  }});
  const rows = ITEMS.map(it => ({{
    slot: it.slot,
    slot_id: it.slot_id,
    item_id: it.item_id,
    rule_point: it.rule_point,
    channel: it.channel,
    title: it.title,
    description: it.description,
    evidence: it.evidence,
    need_photo: it.need_photo,
    image_url: NEW[it.slot_id] || null,
    had_old_remote: it.image_url_remote || null,
    had_old_local: it.image_url || null,
  }}));
  const with_url = rows.filter(r => r.image_url).length;
  const blob = new Blob([JSON.stringify({{n: rows.length, with_new_url: with_url, items: rows}}, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'hard_urls.json';
  a.click();
  toast('скачан hard_urls.json · новых ссылок: ' + with_url);
}};
document.getElementById('btnOnlyImage').onclick = () => {{ onlyImage = true; render(); }};
document.getElementById('btnAll').onclick = () => {{ onlyImage = false; render(); }};
document.getElementById('btnClear').onclick = () => {{
  if (confirm('Очистить все новые ссылки в этой вкладке?')) {{
    Object.keys(NEW).forEach(k => delete NEW[k]);
    render();
  }}
}};
render();
</script>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    print("wrote", OUT, "hard", len(payload))
    print("channel=image", sum(1 for x in payload if x["channel"] == "image"))


if __name__ == "__main__":
    main()
