#!/usr/bin/env python3
"""Prepare the Grok Build publish folder from docs/.

docs/ is the source of truth and stays unchanged. grok-docs/ holds the HTML,
JS, CSS, and Leaflet vendor files the host must serve directly. Listing data,
GeoJSON, and photos are copied into grok-docs/__cursor/assets so the upload
stays under the publish size limit. grok-docs/vercel.json rewrites the app's
existing relative URLs onto those asset paths.
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "docs")
DST = os.path.join(ROOT, "grok-docs")
ASSETS = os.path.join(DST, "__cursor", "assets")

PACK_SUFFIXES = {".html", ".js", ".css"}
PACK_DIRS = {"vendor"}
SKIP_NAMES = {".nojekyll", "cursor-app.json", "vercel.json"}
SKIP_DIRS = {"__cursor"}


def link_or_copy(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.lexists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def should_pack(rel: str) -> bool:
    parts = rel.split(os.sep)
    if parts[0] in PACK_DIRS:
        return True
    return os.path.splitext(rel)[1].lower() in PACK_SUFFIXES


def copy_pack_file(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def main() -> int:
    if not os.path.isdir(SRC):
        print(f"missing {SRC}", file=sys.stderr)
        return 1

    pack_count = 0
    asset_count = 0
    if os.path.isdir(ASSETS):
        shutil.rmtree(ASSETS)

    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, SRC)
            if name in SKIP_NAMES or rel in SKIP_NAMES:
                continue
            if should_pack(rel):
                copy_pack_file(src, os.path.join(DST, rel))
                pack_count += 1
            else:
                link_or_copy(src, os.path.join(ASSETS, rel))
                asset_count += 1

    print(f"packed {pack_count} app files into {DST}")
    print(f"prepared {asset_count} asset files in {ASSETS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
