"""Clear duplicate listing photos (keep first by slot); leave slots empty for user."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"


def sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    seen: set[str] = set()
    cleared = []
    orphan_files: list[Path] = []

    for it in sorted(man["items"], key=lambda x: x["slot"]):
        rel = (it.get("image_url") or "").replace("\\", "/")
        if not rel:
            continue
        path = ETALON / rel
        if not path.exists():
            it["image_url"] = ""
            it["image_url_remote"] = ""
            it["photo_source"] = ""
            cleared.append((it["slot"], "missing"))
            continue
        h = sha(path)
        if h in seen:
            orphan_files.append(path)
            it["image_url"] = ""
            it["image_url_remote"] = ""
            it["photo_source"] = ""
            it["photo_hint"] = ""
            cleared.append((it["slot"], h[:8]))
        else:
            seen.add(h)

    # delete orphan files only if no remaining item points to them
    used = {(x.get("image_url") or "").replace("\\", "/") for x in man["items"]}
    deleted = 0
    for p in orphan_files:
        rel = str(p.relative_to(ETALON)).replace("\\", "/")
        if rel not in used and p.exists():
            try:
                p.unlink()
                deleted += 1
            except OSError:
                pass

    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(man["items"]), encoding="utf-8")

    with_photo = sum(1 for x in man["items"] if x.get("image_url"))
    print("cleared slots", len(cleared), cleared)
    print("deleted files", deleted)
    print("unique photos left", with_photo, "/100")
    print("empty slots", [x["slot"] for x in man["items"] if not x.get("image_url")])


if __name__ == "__main__":
    main()
