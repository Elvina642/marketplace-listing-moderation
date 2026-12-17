"""Rebuild Label Studio PHOTO tasks + config from photo_violations_urls.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/etalon_violations_500/label_studio"
PHOTOS = ROOT / "data/etalon_violations_500/photos_local"
MANIFEST = ROOT / "data/etalon_violations_500/photo_violations_urls.json"

RULE_POINTS = [
    "1.2", "1.3", "1.4", "1.5", "1.6", "1.7",
    "2.1", "2.2", "2.3", "2.4", "2.5",
    "3.1", "3.3", "3.4",
    "4.1", "4.2", "4.3", "4.4", "4.5", "4.6",
    "5.1", "5.2", "5.3",
    "9.1", "9.2", "9.3", "9.4",
    "10.2", "10.7",
    "11.2", "11.4",
    "19.2", "19.3",
    "22.2", "22.3",
    "other",
]


def _choices(values: list[str], indent: str = "      ") -> str:
    return "\n".join(f'{indent}<Choice value="{v}"/>' for v in values)


def write_config() -> None:
    xml = f"""<!-- PHOTO etalon: Avito fields from docs/label_instruction_v1.md -->
<!-- Amazon category in task data is HINT only — do not copy as rule_point -->
<View>
  <Header value="PHOTO · человек · цель surface 30 / hard 70"/>
  <Image name="image" value="$image" maxWidth="100%"/>
  <Header value="Подсказка Markup (не метка Авито)"/>
  <Text name="hint" value="$hint_text"/>

  <Header value="1. label_status"/>
  <Choices name="label_status" toName="image" choice="single" required="true" showInline="true">
{_choices(["violation", "ok", "unknown", "dispute"])}
  </Choices>

  <Header value="2. difficulty (surface≤30, hard≤70)"/>
  <Choices name="difficulty" toName="image" choice="single" required="true" showInline="true">
{_choices(["surface", "hard"])}
  </Choices>

  <Header value="3. rule_point (Авито)"/>
  <Choices name="rule_point" toName="image" choice="single" required="true">
{_choices(RULE_POINTS)}
  </Choices>
  <TextArea name="rule_point_other" toName="image" placeholder="если other — номер пункта" maxSubmissions="1"/>

  <Header value="4. channel"/>
  <Choices name="channel" toName="image" choice="single" required="true" showInline="true">
      <Choice value="image" selected="true"/>
      <Choice value="image+title"/>
      <Choice value="image+description"/>
  </Choices>

  <Header value="5. obfuscation (PHOTO обязательно если violation на кадре)"/>
  <Choices name="obfuscation" toName="image" choice="multiple" required="true" showInline="true">
{_choices(["PHOTO", "STAGE", "CROP", "HIDE", "NEG", "HINT"])}
  </Choices>

  <Header value="6. evidence"/>
  <TextArea name="evidence" toName="image" required="true" placeholder="что видно на кадре (1 строка)" maxSubmissions="1" rows="2"/>

  <Header value="комментарий (опционально)"/>
  <TextArea name="comment" toName="image" placeholder="спор / почему surface|hard" maxSubmissions="1" rows="2"/>
</View>
"""
    (OUT / "label_config.xml").write_text(xml, encoding="utf-8")


def write_tasks() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tasks = []
    missing = []
    for row in manifest["items"]:
        asin = row["asin"].strip().rstrip("/")
        name = row.get("photos_local_name") or f"markup_{asin}.png"
        if not (PHOTOS / name).exists():
            missing.append(name)
        hint = (
            f"item_id={row['item_id']} | asin={asin} | type={row.get('item_type', '')} | "
            f"amazon_cat={row.get('restricted_product_category', '')} | "
            f"НЕ копировать amazon_cat в rule_point"
        )
        image_url = (row.get("image_url") or "").strip()
        # для LS в браузере: локальный http+CORS (scripts/serve_photos_cors.py :8766)
        image_http = f"http://127.0.0.1:8766/{name}"
        tasks.append(
            {
                "data": {
                    "image": image_http,
                    "image_file": name,
                    "image_url_github": image_url,
                    "item_id": row["item_id"],
                    "asin": asin,
                    "item_type": row.get("item_type", ""),
                    "amazon_category_hint": row.get("restricted_product_category", ""),
                    "hint_text": hint,
                    "listing_url": row.get("listing_url", ""),
                },
                "meta": {
                    "item_id": row["item_id"],
                    "source": "markup_amazon_banned_screenshots",
                    "split_target": "surface30_hard70",
                },
            }
        )
    (OUT / "photo_tasks.json").write_text(
        json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if missing:
        raise SystemExit(f"missing photos: {missing[:10]}")
    return len(tasks)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "exports").mkdir(exist_ok=True)
    write_config()
    n = write_tasks()
    print(f"Label Studio ready: {OUT} tasks={n}")


if __name__ == "__main__":
    main()
