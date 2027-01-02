#!/usr/bin/env python3
"""Prepare the Grok Build publish folder from docs/.

docs/ is the source of truth and stays unchanged. grok-docs/ gets a copy of
the static site except the files that would push the host over its unpack or
asset-count limits: listing photos, country shards, and recon_feed.json.
Those stay committed under docs/ and are copied into grok-docs/__cursor/assets.
grok-docs/vercel.json rewrites the app's existing URLs onto those asset paths.
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "docs")
DST = os.path.join(ROOT, "grok-docs")
ASSETS = os.path.join(DST, "__cursor", "assets")

SKIP_NAMES = {"cursor-app.json", "vercel.json"}
ASSET_DIRS = {"img", "shards"}
ASSET_FILES = {"recon_feed.json"}


def link_or_copy(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.lexists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def main() -> int:
    if not os.path.isdir(SRC):
        print(f"missing {SRC}", file=sys.stderr)
        return 1

    pack_count = 0
    asset_count = 0

    if os.path.isdir(ASSETS):
        shutil.rmtree(ASSETS)

    # Drop packed copies of files that now live only in assets.
    for rel in ("img", "shards", "recon_feed.json"):
        path = os.path.join(DST, rel)
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.isfile(path):
            os.remove(path)

    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames[:] = [d for d in dirnames if d != "__cursor"]
        for name in filenames:
            src = os.path.join(dirpath, name)
            rel = os.path.relpath(src, SRC)
            if name in SKIP_NAMES:
                continue
            top = rel.split(os.sep, 1)[0]
            if top in ASSET_DIRS or rel in ASSET_FILES:
                link_or_copy(src, os.path.join(ASSETS, rel))
                asset_count += 1
            else:
                dst = os.path.join(DST, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                pack_count += 1

    print(f"packed {pack_count} site files into {DST}")
    print(f"prepared {asset_count} asset files in {ASSETS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
