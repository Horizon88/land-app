#!/usr/bin/env python3
"""Copy docs/img into the gitignored Grok Build assets folder.

publish-app uploads docs/ as the static site, but that folder packs over the
host's size limit while the listing photos sit in the upload. The photos stay
committed under docs/img for GitHub; this script hardlinks (or copies) them
into docs/__cursor/assets/img so publish-app can store them as app assets.
docs/vercel.json rewrites /img/* to those asset URLs.
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "docs", "img")
DST = os.path.join(ROOT, "docs", "__cursor", "assets", "img")


def link_or_copy(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def main() -> int:
    if not os.path.isdir(SRC):
        print(f"missing {SRC}", file=sys.stderr)
        return 1
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    count = 0
    for dirpath, _, filenames in os.walk(SRC):
        rel = os.path.relpath(dirpath, SRC)
        for name in filenames:
            src = os.path.join(dirpath, name)
            dst = os.path.join(DST, name) if rel == "." else os.path.join(DST, rel, name)
            link_or_copy(src, dst)
            count += 1
    print(f"prepared {count} files in {DST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
