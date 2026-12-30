"""Validate public Montana output without opening any external service."""

import gzip
import json
import math
import re
from collections import Counter

from check_owner_blocks import ROOT, allowed, require
from snowrecon_block_sources import NAME
from snowrecon_block_sources import OUT as SOURCES

DATA = ROOT / "data/snowrecon_owner_windows.json"
DECK = ROOT / "docs/snowrecon_us/owner-windows/layouts.json"
KINDS = {"mixed", "matching", "single"}
TIERS = {
    "pass",
    "discretion",
    "steep terrain review",
    "fail",
    "unverified",
    "boundary review",
    "excluded",
}
STAGES = TIERS | {
    "ordering only",
    "grid incomplete",
    "geometry",
    "tribal",
    "unknown",
    "duplicate",
}


def ledger(block_count):
    counts = Counter()
    seen = set()
    with gzip.open(DATA.with_suffix(".tsv.gz"), "rt") as f:
        require(
            next(f).strip().split("\t")
            == [
                "parcel",
                "component",
                "role",
                "stage",
                "floor_m",
                "low_m",
                "high_m",
                "road_m",
                "upper_cells",
                "return_cells",
                "exposure_cells",
            ]
        )
        for line in f:
            k, group, role, stage, *values = line.rstrip("\n").split("\t")
            require(re.fullmatch(r"\d{17}", k) and k not in seen)
            seen.add(k)
            require(group.isdigit() and 0 <= int(group) <= block_count)
            require(
                role in {"query", "window", "neighbor", "extension"} and stage in STAGES
            )
            require(
                len(values) == 7
                and all(not x or math.isfinite(float(x)) for x in values)
            )
            counts[stage] += 1
    return counts


def check():
    data = json.loads(DATA.read_bytes())
    deck = json.loads(DECK.read_bytes())
    require(
        set(data)
        == {
            "windows",
            "matching",
            "mixed",
            "extended_lots",
            "root_lots",
            "reserved_bytes",
            "block_sizes",
            "removed",
            "batch_counts",
            "ordered",
            "evaluated",
            "eligible_geometry",
            "outcomes",
            "shortlist",
            "sources",
            "tiers",
        }
    )
    require(ledger(sum(data["block_sizes"].values())) == data["outcomes"])
    require(
        all(
            size.isdecimal() and 2 <= int(size) <= data["eligible_geometry"]
            for size in data["block_sizes"]
        )
    )
    for name, window in data["windows"].items():
        require(
            re.fullmatch(
                r"(?:swan-bigbelt|garnet|bigbelt-seam|central|swmt|mtid-gaps/fits|clearwater/mt-fits)/[a-z0-9-]+|(?:wave2|panhandle)/[A-Za-z ]+|bitterroot|inholdings",
                name,
            )
        )
        require(
            set(window)
            == {
                "bounds",
                "floor_m",
                "records",
                "usable_geometry",
                "pairs",
                "matching",
                "cap",
                "matching_cap",
                "edge",
                "matching_edge",
            }
        )
        require(
            len(window["bounds"]) == 4
            and all(math.isfinite(v) for v in window["bounds"])
        )
        require(all(math.isfinite(v) for k, v in window.items() if k != "bounds"))
    categories = (
        KINDS
        | TIERS
        | STAGES
        | {
            "cap",
            "edge",
            "either",
            "pairs",
            "records",
            "removed",
            "invalid ID",
            "vertical",
            "road",
            "upper slope",
            "return slope",
            "ordered",
        }
    )

    def totals(v):
        if isinstance(v, dict):
            for k, x in v.items():
                require(k in categories)
                totals(x)
        elif isinstance(v, list):
            for x in v:
                totals(x)
        else:
            require(type(v) is int and v >= 0)

    for k, v in data.items():
        if k not in {"windows", "sources", "shortlist", "block_sizes"}:
            totals(v)

    for row in json.loads(SOURCES.read_bytes()):
        require(set(row) == {"service", "scripts", "fields"})
        require(
            re.fullmatch(r"https://[\w./%-]+/(?:Feature|Map)Server/\d+", row["service"])
        )
        require(
            all(
                re.fullmatch(r"snowrecon_\w+", s)
                and row["service"] in (ROOT / "scripts" / (s + ".py")).read_text()
                for s in row["scripts"]
            )
        )
        require(all(NAME.fullmatch(v) for v in row["fields"] or []))
    allowed(data["sources"])
    original = {
        " + ".join(sorted(v["seed"])): key
        for key, v in json.loads(
            (ROOT / "data/snowrecon_us_owner_blocks.json").read_bytes()
        )["seeds"].items()
    }
    measured = {}
    for item in data["shortlist"]:
        r = item.copy()
        kind = r.pop("category")
        require(kind in KINDS and r["same_owner"] == (kind != "mixed"))
        require(
            1 <= len(r["parcels"]) <= 5
            and all(re.fullmatch(r"\d{17}", k) for k in r["parcels"])
        )
        for k in ("vertical_10m", "road_10m"):
            require(math.isfinite(r.pop(k)))
        allowed(r)
        if "gates" in r:
            measured[" + ".join(r["parcels"])] = r
    require(set(deck) == {"rows"} and len(measured) == len(deck["rows"]))
    for row in deck["rows"]:
        r = row.copy()
        require(re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z]+)?, MT", r.pop("area")))
        allowed(r)
        source = measured.pop(r["parcel"])
        require(
            r["snowrecon_id"]
            == original.get(r["parcel"], "MB-" + r["parcel"].replace(" + ", "-"))
        )
        require(
            all(
                r[k] == source[k]
                for k in (
                    "tier",
                    "same_owner",
                    "vertical_m",
                    "return_m",
                    "gates",
                    "strips",
                )
            )
        )
        require(
            all(v["status"] == "strip" and v["max_depth_m"] <= 5 for v in r["strips"])
        )
        missed = {k for k, g in r["gates"].items() if g["pass"] is not True}
        if r["tier"] in {"pass", "steep terrain review", "discretion"}:
            require(r["return_clear"] and r["cat_clear"])
            if r["tier"] == "discretion":
                require(len(missed) == 1 and -5 <= r["shortfall"]["margin"] < 0)
            else:
                require(
                    missed
                    == ({"steep"} if r["tier"] == "steep terrain review" else set())
                )
    other = json.loads((DECK.parent.parent / "owner-blocks/layouts.json").read_bytes())
    valid = {r["snowrecon_id"] for r in deck["rows"] + other["rows"]}
    for k, overlaps in json.loads(
        DECK.with_name("ski-areas.json").read_bytes()
    ).items():
        require(k in valid)
        for hit in overlaps:
            require(
                set(hit) == {"way", "area_m2", "pct"}
                and type(hit["way"]) is int
                and hit["way"] > 0
                and 0 < hit["pct"] <= 100.000001
                and math.isfinite(hit["area_m2"])
                and hit["area_m2"] > 0
            )
    print("Checked connected parcel windows", len(data["windows"]), len(deck["rows"]))


if __name__ == "__main__":
    check()
