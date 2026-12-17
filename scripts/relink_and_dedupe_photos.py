"""Re-link orphan photo files by slot in filename, then drop content duplicates."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETALON = ROOT / "data" / "etalon_violations_500"
MAN = ETALON / "photo_listings_100_manifest.json"
HTML = ETALON / "photo_listings_100_review.html"

SLOT_RE = re.compile(r"(?:hard|surface)_\d+_(\d{3})")


def sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


def main():
    man = json.loads(MAN.read_text(encoding="utf-8"))
    by_slot = {x["slot"]: x for x in man["items"]}

    # 1) relink orphans whose name contains slot
    relinked = 0
    for folder in ("photos_hard_covers", "photos_surface_filled"):
        d = ETALON / folder
        if not d.exists():
            continue
        for p in sorted(d.glob("*")):
            if not p.is_file():
                continue
            m = SLOT_RE.search(p.name)
            if not m:
                continue
            slot = int(m.group(1))
            it = by_slot.get(slot)
            if not it:
                continue
            rel = f"{folder}/{p.name}"
            cur = (it.get("image_url") or "").replace("\\", "/")
            if cur:
                # already has a working file?
                if (ETALON / cur).exists():
                    continue
            it["image_url"] = rel
            if not it.get("image_url_remote"):
                it["image_url_remote"] = ""
            relinked += 1
            print("relink", slot, rel)

    # 2) dedupe by hash: keep lowest slot, clear others, delete orphan files
    seen: dict[str, int] = {}
    cleared = []
    for it in sorted(man["items"], key=lambda x: x["slot"]):
        rel = (it.get("image_url") or "").replace("\\", "/")
        if not rel:
            continue
        path = ETALON / rel
        if not path.exists():
            it["image_url"] = ""
            it["image_url_remote"] = ""
            it["photo_source"] = ""
            cleared.append(it["slot"])
            continue
        h = sha(path)
        if h in seen:
            print("dup clear", it["slot"], "kept", seen[h])
            it["image_url"] = ""
            it["image_url_remote"] = ""
            it["photo_source"] = ""
            it["photo_hint"] = ""
            cleared.append(it["slot"])
        else:
            seen[h] = it["slot"]

    used = {(x.get("image_url") or "").replace("\\", "/") for x in man["items"] if x.get("image_url")}
    deleted = 0
    for folder in ("photos_hard_covers", "photos_surface_filled"):
        d = ETALON / folder
        if not d.exists():
            continue
        for p in list(d.glob("*")):
            if not p.is_file():
                continue
            rel = f"{folder}/{p.name}"
            if rel not in used:
                try:
                    p.unlink()
                    deleted += 1
                except OSError:
                    pass

    man["items"] = sorted(by_slot.values(), key=lambda x: x["slot"])
    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "b", ROOT / "scripts" / "build_photo_listings_page.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    HTML.write_text(mod.build_html(man["items"]), encoding="utf-8")

    with_photo = [x["slot"] for x in man["items"] if x.get("image_url")]
    empty = [x["slot"] for x in man["items"] if not x.get("image_url")]
    # verify uniqueness
    hashes = []
    for x in man["items"]:
        rel = (x.get("image_url") or "").replace("\\", "/")
        if rel:
            hashes.append(sha(ETALON / rel))
    print("relinked", relinked)
    print("cleared dups/missing", cleared)
    print("deleted unused files", deleted)
    print("unique photos", len(with_photo), "unique hashes", len(set(hashes)))
    print("empty", empty)


if __name__ == "__main__":
    main()
