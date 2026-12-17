"""Раздача photos_local с CORS для Label Studio (localhost)."""
from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "data/etalon_violations_500/photos_local"


class CORSHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.end_headers()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args()
    if not PHOTOS.exists():
        raise SystemExit(f"нет папки {PHOTOS}")
    handler = partial(CORSHandler, directory=str(PHOTOS))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"serving {PHOTOS}")
    print(f"http://127.0.0.1:{args.port}/markup_B077XLKLBH.png")
    print("оставьте окно открытым; в LS image = http://127.0.0.1:8766/<file>")
    server.serve_forever()


if __name__ == "__main__":
    main()
