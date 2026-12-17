"""Build self-contained hard-pool review HTML page."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL = ROOT / "data" / "etalon_violations_500" / "hard_review_pool.json"
OUT = ROOT / "data" / "etalon_violations_500" / "hard_review.html"


def main() -> None:
    items = json.loads(POOL.read_text(encoding="utf-8"))
    data_js = json.dumps(items, ensure_ascii=False)
    html = TEMPLATE.replace("__DATA__", data_js)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(items)} items)")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Ревью hard-пула</title>
<style>
  :root {
    --bg: #f3f1ec;
    --panel: #fffdf8;
    --ink: #1c1a16;
    --muted: #6b655c;
    --line: #ddd6c8;
    --accent: #1a6b4a;
    --accent-soft: #e4f2eb;
    --card: #ffffff;
    --shadow: 0 10px 30px rgba(40, 32, 18, 0.08);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Segoe UI", "IBM Plex Sans", system-ui, sans-serif;
    color: var(--ink);
    background:
      radial-gradient(1200px 500px at 10% -10%, #efe6d6 0%, transparent 55%),
      radial-gradient(900px 400px at 100% 0%, #dce9e1 0%, transparent 50%),
      var(--bg);
    min-height: 100vh;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 1rem 1.25rem;
    border-bottom: 1px solid var(--line);
    background: rgba(255,253,248,0.9);
    backdrop-filter: blur(8px);
    position: sticky;
    top: 0;
    z-index: 5;
  }
  header h1 {
    margin: 0;
    font-size: 1.05rem;
    font-weight: 650;
    letter-spacing: 0.01em;
  }
  .meta-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    color: var(--muted);
    font-size: 0.85rem;
  }
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.2rem 0.55rem;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: #fff;
  }
  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1.35fr) minmax(320px, 0.85fr);
    gap: 1rem;
    padding: 1rem 1.25rem 2rem;
    max-width: 1200px;
    margin: 0 auto;
  }
  @media (max-width: 900px) {
    .layout { grid-template-columns: 1fr; }
  }
  .card, .panel {
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 14px;
    box-shadow: var(--shadow);
  }
  .listing {
    padding: 1.15rem 1.25rem 1.35rem;
  }
  .listing .city {
    color: var(--muted);
    font-size: 0.9rem;
    margin-bottom: 0.35rem;
  }
  .listing .title {
    font-size: 1.45rem;
    line-height: 1.25;
    margin: 0 0 0.55rem;
    font-weight: 700;
  }
  .listing .price {
    font-size: 1.55rem;
    font-weight: 750;
    margin: 0 0 1rem;
  }
  .listing .desc {
    white-space: pre-wrap;
    line-height: 1.5;
    font-size: 1rem;
    margin: 0;
  }
  .photo-slot {
    margin: 0 0 1rem;
    height: 180px;
    border-radius: 10px;
    border: 1px dashed #c9c0b0;
    background:
      repeating-linear-gradient(-45deg, #f7f3ea, #f7f3ea 10px, #f0ebe1 10px, #f0ebe1 20px);
    display: grid;
    place-items: center;
    color: var(--muted);
    font-size: 0.9rem;
  }
  .fields {
    display: grid;
    gap: 0.55rem;
    margin-top: 1.1rem;
    padding-top: 1rem;
    border-top: 1px solid var(--line);
  }
  .field {
    display: grid;
    grid-template-columns: 120px 1fr;
    gap: 0.5rem;
    font-size: 0.92rem;
  }
  .field .k { color: var(--muted); }
  .field .v { word-break: break-word; }
  .panel { padding: 1rem 1.1rem 1.2rem; }
  .panel h2 {
    margin: 0 0 0.75rem;
    font-size: 1rem;
  }
  .sources {
    display: grid;
    gap: 0.65rem;
    margin-bottom: 1rem;
  }
  .quote {
    background: var(--panel);
    border-left: 3px solid var(--accent);
    padding: 0.55rem 0.7rem;
    font-size: 0.88rem;
    color: #333;
  }
  .quote .label {
    display: block;
    color: var(--muted);
    font-size: 0.75rem;
    margin-bottom: 0.2rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  label.block {
    display: block;
    font-size: 0.85rem;
    color: var(--muted);
    margin: 0.7rem 0 0.35rem;
  }
  .stars, .verdict {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }
  .stars button, .verdict button, .nav button, .toolbar button, select {
    border: 1px solid var(--line);
    background: #fff;
    border-radius: 8px;
    padding: 0.4rem 0.7rem;
    cursor: pointer;
    font: inherit;
  }
  .stars button.active {
    background: var(--accent-soft);
    border-color: var(--accent);
    color: var(--accent);
    font-weight: 650;
  }
  .verdict button.active-keep { background: #e8f6ee; border-color: #2f8a57; }
  .verdict button.active-drop { background: #fdeceb; border-color: #c44; }
  .verdict button.active-rewrite { background: #fff4e5; border-color: #d0892a; }
  textarea {
    width: 100%;
    min-height: 110px;
    resize: vertical;
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 0.65rem 0.75rem;
    font: inherit;
    background: #fff;
  }
  .nav {
    display: flex;
    gap: 0.5rem;
    margin-top: 0.9rem;
    flex-wrap: wrap;
  }
  .nav button.primary {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
    font-weight: 600;
  }
  .toolbar { display: flex; gap: 0.45rem; flex-wrap: wrap; align-items: center; }
  .hint { color: var(--muted); font-size: 0.8rem; margin-top: 0.55rem; }
  .status { font-size: 0.85rem; color: var(--accent); min-height: 1.2em; margin-top: 0.4rem; }
  .progress {
    height: 6px;
    background: #ebe4d8;
    border-radius: 999px;
    overflow: hidden;
    margin-top: 0.7rem;
  }
  .progress > span {
    display: block;
    height: 100%;
    background: var(--accent);
    width: 0%;
  }
</style>
</head>
<body>
<header>
  <div>
    <h1>Ревью hard-пула</h1>
    <div class="meta-bar">
      <span class="pill" id="counter">0 / 0</span>
      <span class="pill" id="rated">оценено: 0</span>
      <span class="pill" id="current-id">—</span>
    </div>
  </div>
  <div class="toolbar">
    <select id="diffFilter" title="Фильтр по сложности"></select>
    <select id="groupFilter" title="Фильтр по группе"></select>
    <button type="button" id="btnExport">Скачать оценки JSON</button>
    <button type="button" id="btnClear">Сбросить локальные</button>
  </div>
</header>

<main class="layout">
  <section class="card listing" aria-label="Объявление">
    <div class="city" id="city">—</div>
    <h2 class="title" id="title">—</h2>
    <div class="price" id="price">—</div>
    <div class="photo-slot" id="photoSlot">фото нет (text-only etalon)</div>
    <p class="desc" id="description">—</p>
    <div class="fields">
      <div class="field"><div class="k">difficulty</div><div class="v" id="difficulty">—</div></div>
      <div class="field"><div class="k">group</div><div class="v" id="group">—</div></div>
      <div class="field"><div class="k">rule_point</div><div class="v" id="rule">—</div></div>
      <div class="field"><div class="k">obfuscation</div><div class="v" id="obf">—</div></div>
      <div class="field"><div class="k">channel</div><div class="v" id="channel">—</div></div>
      <div class="field"><div class="k">evidence</div><div class="v" id="evidence">—</div></div>
      <div class="field"><div class="k">status</div><div class="v" id="statusLabel">—</div></div>
    </div>
  </section>

  <aside class="panel" aria-label="Оценка">
    <h2>Источники / формулировки</h2>
    <div class="sources">
      <div class="quote"><span class="label">policy</span><span id="qPolicy">—</span></div>
      <div class="quote"><span class="label">example</span><span id="qExample">—</span></div>
      <div class="quote"><span class="label">technique</span><span id="qTech">—</span></div>
      <div class="quote"><span class="label">phrasing_copy</span><span id="qPhrase">—</span></div>
    </div>

    <label class="block">Однородность с остальным hard-пулом (1=чужеродный, 5=типичный)</label>
    <div class="stars" id="homogeneity">
      <button type="button" data-v="1">1</button>
      <button type="button" data-v="2">2</button>
      <button type="button" data-v="3">3</button>
      <button type="button" data-v="4">4</button>
      <button type="button" data-v="5">5</button>
    </div>

    <label class="block">Вердикт</label>
    <div class="verdict" id="verdict">
      <button type="button" data-v="keep">оставить</button>
      <button type="button" data-v="rewrite">переписать</button>
      <button type="button" data-v="drop">выкинуть</button>
    </div>

    <label class="block" for="comment">Комментарий</label>
    <textarea id="comment" placeholder="что не так / чем хорош / как поправить"></textarea>

    <div class="nav">
      <button type="button" id="btnPrev">← назад</button>
      <button type="button" class="primary" id="btnSaveNext">сохранить и далее →</button>
      <button type="button" id="btnSkip">пропустить</button>
    </div>
    <div class="progress"><span id="progressBar"></span></div>
    <div class="status" id="saveStatus"></div>
    <p class="hint">Оценки в localStorage. В конце — «Скачать оценки JSON». Стрелки ← → тоже работают (если не в комментарии).</p>
  </aside>
</main>

<script>
const ITEMS = __DATA__;
const STORAGE_KEY = "hard_pool_review_v1";

let filterGroup = "all";
let filterDiff = "hard";
let idx = 0;
let reviews = loadReviews();

function loadReviews() {
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}"); }
  catch { return {}; }
}
function persist() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(reviews));
}
function filtered() {
  return ITEMS.filter(x => {
    const d = x.difficulty || "hard";
    if (filterDiff === "nonhard" && d === "hard") return false;
    if (filterDiff !== "all" && filterDiff !== "nonhard" && d !== filterDiff) return false;
    if (filterGroup !== "all" && x.group !== filterGroup) return false;
    return true;
  });
}
function current() {
  const list = filtered();
  return list[idx] || null;
}
function money(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return v || "—";
  return new Intl.NumberFormat("ru-RU").format(n) + " ₽";
}
function setText(id, val) {
  document.getElementById(id).textContent = val || "—";
}
function render() {
  const list = filtered();
  if (!list.length) {
    setText("title", "Нет примеров в фильтре");
    return;
  }
  if (idx >= list.length) idx = list.length - 1;
  if (idx < 0) idx = 0;
  const item = list[idx];
  setText("counter", (idx + 1) + " / " + list.length);
  setText("rated", "оценено: " + Object.keys(reviews).length);
  setText("current-id", item.item_id);
  setText("city", item.city);
  setText("title", item.title);
  setText("price", money(item.price));
  setText("description", item.description);
  setText("difficulty", item.difficulty || "—");
  setText("group", item.group);
  setText("rule", item.rule_point);
  setText("obf", item.obfuscation);
  setText("channel", item.channel);
  setText("evidence", item.evidence);
  setText("statusLabel", item.label_status);
  setText("qPolicy", item.source_policy_quote);
  setText("qExample", item.source_example_quote);
  setText("qTech", item.source_technique_note);
  setText("qPhrase", item.phrasing_copy);
  document.getElementById("photoSlot").textContent =
    item.obfuscation === "PHOTO"
      ? "PHOTO-кейс: картинки нет, смотри текст/evidence"
      : "фото нет (text-only etalon)";

  const rev = reviews[item.item_id] || {};
  document.getElementById("comment").value = rev.comment || "";
  document.querySelectorAll("#homogeneity button").forEach(b => {
    b.classList.toggle("active", String(rev.homogeneity || "") === b.dataset.v);
  });
  document.querySelectorAll("#verdict button").forEach(b => {
    b.className = "";
    if (rev.verdict === b.dataset.v) b.classList.add("active-" + b.dataset.v);
  });
  const ratedInFilter = Object.keys(reviews).filter(id => list.some(x => x.item_id === id)).length;
  const pct = list.length ? Math.round((ratedInFilter / list.length) * 100) : 0;
  document.getElementById("progressBar").style.width = pct + "%";
  document.getElementById("saveStatus").textContent = "";
}
function saveCurrent(advance) {
  const item = current();
  if (!item) return;
  const hBtn = document.querySelector("#homogeneity button.active");
  const vBtn = document.querySelector("#verdict button[class^='active']");
  reviews[item.item_id] = {
    item_id: item.item_id,
    group: item.group,
    title: item.title,
    homogeneity: hBtn ? Number(hBtn.dataset.v) : null,
    verdict: vBtn ? vBtn.dataset.v : null,
    comment: document.getElementById("comment").value.trim(),
    updated_at: new Date().toISOString()
  };
  persist();
  document.getElementById("saveStatus").textContent = "сохранено";
  if (advance) {
    const list = filtered();
    if (idx < list.length - 1) idx += 1;
  }
  render();
}
function initFilters() {
  const dsel = document.getElementById("diffFilter");
  const counts = {
    all: ITEMS.length,
    nonhard: ITEMS.filter(x => (x.difficulty || "") !== "hard").length,
    surface: ITEMS.filter(x => x.difficulty === "surface").length,
    photo_text: ITEMS.filter(x => x.difficulty === "photo_text").length,
    hard: ITEMS.filter(x => x.difficulty === "hard").length,
  };
  dsel.innerHTML =
    '<option value="nonhard">сначала не hard (' + counts.nonhard + ")</option>" +
    '<option value="surface">только surface (' + counts.surface + ")</option>" +
    '<option value="photo_text">только photo_text (' + counts.photo_text + ")</option>" +
    '<option value="hard">только hard (' + counts.hard + ")</option>" +
    '<option value="all">все (' + counts.all + ")</option>";
  dsel.value = filterDiff;
  dsel.addEventListener("change", () => {
    filterDiff = dsel.value;
    idx = 0;
    render();
  });

  const sel = document.getElementById("groupFilter");
  const groups = [...new Set(ITEMS.map(x => x.group))].sort();
  sel.innerHTML = '<option value="all">все группы</option>' +
    groups.map(g => '<option value="' + g + '">' + g + "</option>").join("");
  sel.addEventListener("change", () => {
    filterGroup = sel.value;
    idx = 0;
    render();
  });
}

document.getElementById("homogeneity").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  document.querySelectorAll("#homogeneity button").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
});
document.getElementById("verdict").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  document.querySelectorAll("#verdict button").forEach(x => { x.className = ""; });
  b.classList.add("active-" + b.dataset.v);
});
document.getElementById("btnPrev").addEventListener("click", () => {
  if (idx > 0) { idx -= 1; render(); }
});
document.getElementById("btnSkip").addEventListener("click", () => {
  const list = filtered();
  if (idx < list.length - 1) { idx += 1; render(); }
});
document.getElementById("btnSaveNext").addEventListener("click", () => saveCurrent(true));
document.getElementById("btnExport").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify({
    reviews,
    exported_at: new Date().toISOString(),
    pool: "hard_review_pool"
  }, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "hard_review_ratings.json";
  a.click();
  URL.revokeObjectURL(a.href);
});
document.getElementById("btnClear").addEventListener("click", () => {
  if (!confirm("Сбросить все локальные оценки?")) return;
  reviews = {};
  persist();
  render();
});
document.addEventListener("keydown", e => {
  if (e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT") return;
  if (e.key === "ArrowRight") saveCurrent(true);
  if (e.key === "ArrowLeft" && idx > 0) { idx -= 1; render(); }
});

initFilters();
render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
