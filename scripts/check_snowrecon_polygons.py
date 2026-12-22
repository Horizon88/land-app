#!/usr/bin/env python3
"""Offline checks for SnowRecon polygon generation."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "snowrecon_polygons.py")
PLOTS = os.path.join(ROOT, "docs", "snowrecon_plots.geojson")
PARCELS = os.path.join(ROOT, "docs", "snowrecon_parcels.geojson")


def fail(msg):
    print("FAIL", msg)
    return 1


def main():
    plots = json.load(open(PLOTS, encoding="utf-8"))
    parcels = json.load(open(PARCELS, encoding="utf-8"))
    ids = {ft["properties"]["id"] for ft in plots["features"]}
    for needed in ("RN-17", "FN-02", "MT-O08", "E01-04", "MP-01", "N44-02"):
        if needed not in ids:
            return fail(f"missing plot {needed}")

    for ft in parcels["features"]:
        label = str((ft.get("properties") or {}).get("label") or "")
        if any(s in label for s in ("Eagles Roost", "Bourne Ridge", " Rd,", " Ln,")):
            return fail(f"address-like parcel label: {label}")

    # Exercise the missing-input path only in a disposable tree. In particular,
    # developer scan paths must never turn this negative check into a real build.
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("scripts", "data", "docs"):
            os.mkdir(os.path.join(tmp, folder))
        for path in (SCRIPT, os.path.join(ROOT, "scripts", "shards.py"),
                     os.path.join(ROOT, "data", "snowrecon_outlines.geojson"), PLOTS, PARCELS):
            shutil.copy(path, os.path.join(tmp, os.path.relpath(path, ROOT)))
        env = {k: v for k, v in os.environ.items()
               if not (k.startswith("SNOWRECON_") and k.endswith("_GEOJSON"))}
        proc = subprocess.run(
            [sys.executable, os.path.join(tmp, "scripts", "snowrecon_polygons.py")],
            cwd=tmp, env=env, capture_output=True, text=True,
        )
        if proc.returncode == 0 or "candidate scans not provided" not in proc.stderr:
            return fail("expected missing candidate scans")
        for path in (PLOTS, PARCELS):
            copy = os.path.join(tmp, "docs", os.path.basename(path))
            with open(path, "rb") as original, open(copy, "rb") as generated:
                if original.read() != generated.read():
                    return fail("failed generation overwrote " + os.path.basename(path))

    print("ok", len(ids), "plots", len(parcels["features"]), "parcels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
