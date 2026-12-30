"""Closed publication vocabulary. No free text from service attributes."""

import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARCEL = r"\d{17}"
ID = r"(?:CW-MT-\d{17}|W2-MT-\d{17}|ASM-MT-[0-9A-F]{16}|MT-[0-9A-F]{16}|MB-\d{17}(?:-\d{17}){0,4})"
WINDOW = r"window-(?:(?:add-)?OB-\d{3}|ASM-MT-[0-9A-F]{16})"
FIELDS = {
    "benchmark_parcels",
    "boundary_review",
    "seeds",
    "blocks",
    "lots",
    "layouts",
    "counts",
    "outcomes",
    "steep_replay",
    "steep_reviews",
    "sources",
    "reserved_bytes",
    "rows",
    "seed",
    "block_ids",
    "enumerated",
    "floor_m",
    "singles",
    "mixed",
    "same",
    "area_m2",
    "pad",
    "state",
    "order_10m",
    "context",
    "outcome",
    "low",
    "high",
    "steep_m2",
    "gentle_m2",
    "exposure_pct",
    "road_m",
    "state_public",
    "state_easement",
    "forest",
    "land_trust",
    "exchange_federal",
    "exchange_nonfederal",
    "max_depth_m",
    "fraction",
    "bounds_utm12",
    "status",
    "parcels",
    "same_owner",
    "origins",
    "window",
    "id",
    "gates",
    "steep_max_run_m",
    "return_m",
    "vertical_m",
    "days",
    "shortfall",
    "tier",
    "cat_clear",
    "return_clear",
    "cat_line",
    "descent",
    "reused",
    "drop",
    "pct_25_35",
    "pct_35_plus",
    "ski_25_35_ac",
    "reason",
    "conflicts",
    "floor",
    "vertical",
    "steep",
    "intermediate",
    "road",
    "capacity",
    "transport",
    "value",
    "margin",
    "threshold",
    "pass",
    "ski_ac",
    "gate",
    "epsg",
    "bounds",
    "grid_m",
    "source_m",
    "products",
    "windows",
    "url",
    "cog",
    "crs",
    "snowrecon_id",
    "parcel",
    "lat",
    "lon",
    "geometry",
    "type",
    "coordinates",
    "parcel_shapes",
    "area",
    "m2",
    "strips",
    "layer",
    "state_easement_m2",
    "land_trust_m2",
    "exchange_m2",
    "sweet_restriction",
}
LABELS = {
    "base",
    "north",
    "west",
    "east",
    "south",
    "base-north",
    "base-west",
    "base-north-west",
    "base-north-west-east-south",
    "ordering only",
    "shortlisted",
    "boundary review",
    "strip",
    "boundary_review",
    "pass",
    "fail",
    "discretion",
    "steep terrain review",
    "unverified",
    "excluded",
    "private status unverified",
    "public conflict or split",
    "public exclusion",
    "split after clipping",
    "incomplete coverage",
    "non-COG",
    "no TNM products",
    "unverified R0 floor",
    "extension",
    "mixed",
    "balanced",
    "block",
    "high_corner",
    "grid",
    "pad",
    "state",
    "Polygon",
    "MultiPolygon",
    "intermediate",
    "floor",
    "vertical",
}
VALUE = re.compile(
    f"{PARCEL}|{ID}|{WINDOW}|neighbor-\\d{{17}}|\\d{{17}}(?: \\+ \\d{{17}}){{1,4}}|EPSG:(?:269|326)1[12]|(?:(?:Gallatin|Madison|Park|Meagher|Broadwater|Sweet Grass)(?: / )?){{1,5}}, MT|https://prd-tnm\\.s3\\.amazonaws\\.com/StagedProducts/Elevation/1m/Projects/[A-Za-z0-9_-]+/TIFF/USGS_[A-Za-z0-9_-]+\\.tif"
)


def require(ok):
    if not ok:
        raise ValueError("Invalid Montana block publication")


def allowed(obj):
    if isinstance(obj, dict):
        for key, v in obj.items():
            require(
                key in FIELDS
                or key in LABELS
                or re.fullmatch(f"{PARCEL}|{ID}|{WINDOW}", key)
            )
            allowed(v)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            allowed(x)
    elif isinstance(obj, str):
        require(obj in LABELS or VALUE.fullmatch(obj))
    else:
        require(obj is None or type(obj) in (int, bool, float) and math.isfinite(obj))


def validate(report, deck):
    allowed(report)
    allowed(deck)
    ids = set()
    for r in report["layouts"]:
        require(type(r["same_owner"]) is bool)
        require(
            1 <= len(r["parcels"]) <= 5
            and all(re.fullmatch(PARCEL, k) for k in r["parcels"])
        )
        require(r["id"] not in ids)
        ids.add(r["id"])
    for row in deck["rows"]:
        require(row["snowrecon_id"] in ids and type(row["same_owner"]) is bool)
        require(
            all(x["status"] == "strip" and x["max_depth_m"] <= 5 for x in row["strips"])
        )
        require(
            all(
                report["lots"][k]["outcome"] != "boundary review"
                for k in row["parcel"].split(" + ")
            )
        )
        if row["tier"] == "pass":
            require(all(g["pass"] is True for g in row["gates"].values()))
        if row["tier"] == "steep terrain review":
            require(
                row["cat_clear"]
                and row["return_clear"]
                and [k for k, v in row["gates"].items() if not v["pass"]] == ["steep"]
            )
    print("Checked Montana block layouts", len(ids))


def check():
    validate(
        json.loads((ROOT / "data/snowrecon_us_owner_blocks.json").read_bytes()),
        json.loads((ROOT / "docs/snowrecon_us/owner-blocks/layouts.json").read_bytes()),
    )


if __name__ == "__main__":
    check()
