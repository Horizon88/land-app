"""Backup B. Publish only municipality-level facts, independent of plot assets."""
from datetime import date, datetime
import json
import math
from pathlib import Path
import re

if __package__:
    from .hokkaido_landsale_scrape import AUCTION, MIN_AREA, OUT, PDF, PLACES
else:
    from hokkaido_landsale_scrape import AUCTION, MIN_AREA, OUT, PDF, PLACES

ROOT = Path(__file__).resolve().parents[1]
NAME = "snowrecon_landsale.json"
COUNTS = {"planned_pdfs", "planned_rows", "keyword_hits", "sapporo", "land_auctions"}
FIELDS = {"municipality", "area_m2", "status", "notice", "location_basis", "blocker"}


def require(ok):
    if not ok:
        raise ValueError("invalid public land snapshot")


def validate(data):
    require(set(data) == {"checked_at", "counts", "leads"})
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", data["checked_at"]))
    datetime.fromisoformat(data["checked_at"])
    counts = data["counts"]
    require(set(counts) == COUNTS and all(type(v) is int and v >= 0 for v in counts.values()))
    require(counts["land_auctions"] <= counts["sapporo"] <= counts["keyword_hits"])
    require(isinstance(data["leads"], list))
    for row in data["leads"]:
        auction = row["status"] == "auction"
        require(set(row) == (FIELDS | {"opens", "closes", "estimate_yen"} if auction else FIELDS))
        require(row["municipality"] in PLACES and row["location_basis"] == "municipality")
        require(row["blocker"] in ("district_unresolved", "parcel_review"))
        area = row["area_m2"]
        require(type(area) in (int, float) and math.isfinite(area) and area >= MIN_AREA)
        if auction:
            require(AUCTION.fullmatch(row["notice"]))
            require(type(row["estimate_yen"]) is int and row["estimate_yen"] > 0)
            require(date.fromisoformat(row["opens"]) <= date.fromisoformat(row["closes"]))
        else:
            require(row["status"] == "planned" and PDF.fullmatch(row["notice"]))
    auctions = sum(r["status"] == "auction" for r in data["leads"])
    require(auctions <= counts["land_auctions"] and len(data["leads"]) - auctions <= counts["planned_rows"])


def check(root=ROOT):
    raw = (root / "data" / NAME).read_bytes()
    validate(json.loads(raw))
    require(raw == (root / "docs" / NAME).read_bytes())


if __name__ == "__main__":
    snapshot = json.loads(OUT.read_bytes())
    validate(snapshot)
    for folder in ("data", "docs"):
        (ROOT / folder / NAME).write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    check()
    print(len(snapshot["leads"]), ">=3 ha | 0 located | gates unassessed | 0 map features")
