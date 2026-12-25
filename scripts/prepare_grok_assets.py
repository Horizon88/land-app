#!/usr/bin/env python3
"""Prepare the Grok Build publish folder from docs/.

docs/ is the source of truth and stays unchanged. grok-docs/ gets a copy of
the static site except listing photos. Those photos stay committed under
docs/img and are copied into grok-docs/__cursor/assets/img so the upload
stays under the host size and asset-count limits. grok-docs/vercel.json
rewrites /img/* onto those asset URLs.
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "docs")
DST = os.path.join(ROOT, "grok-docs")
ASSETS = os.path.join(DST, "__cursor", "assets")
IMG_SRC = os.path.join(SRC, "img")
IMG_DST = os.path.join(ASSETS, "img")

SKIP_NAMES = {"cursor-app.json", "vercel.json"}
SKIP_DIRS = {"__cursor", "img"}


def link_or_copy(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.lexists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def main() -> int:
    if not os.path.isdir(SRC) or not os.path.isdir(IMG_SRC):
        print(f"missing {SRC} or {IMG_SRC}", file=sys.stderr)
        return 1

    pack_count = 0
    asset_count = 0

    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, SRC)
            if name in SKIP_NAMES:
                continue
            dst = os.path.join(DST, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            pack_count += 1

    if os.path.isdir(IMG_DST):
        shutil.rmtree(IMG_DST)
    for dirpath, _, filenames in os.walk(IMG_SRC):
        for name in filenames:
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, IMG_SRC)
            link_or_copy(src, os.path.join(IMG_DST, rel))
            asset_count += 1

    print(f"packed {pack_count} site files into {DST}")
    print(f"prepared {asset_count} photo assets in {IMG_DST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
