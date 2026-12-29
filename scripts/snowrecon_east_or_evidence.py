"""Build the Eastern Oregon evidence ledger. Never write the gated parcel bundle."""

import json
from collections import Counter

if __package__:
    from . import snowrecon_us_gates as us
else:
    import snowrecon_us_gates as us

OUT = us.ROOT / "docs/snowrecon_us/east-or"
LEDGER = OUT.parent / "east-or-evidence" / "index.json"
REFERENCES = {
    "Wallowa": (45.399, -117.322),
    "Grant": (44.508, -119.096),
    "Baker": (44.667, -117.543),
    "Harney": (42.722, -118.68),
}
CRESTS = {
    "Wallowa": "wallowas",
    "Grant": "blue",
    "Baker": "elkhorns",
    "Harney": "steens",
}


def crest(row):
    return "wallowas" if row["area"].startswith("Wallowas,") else CRESTS[row["county"]]


def diagnostic(f):
    return {k: f[k] for k in ("n", "r2", "floor_m", "se_m")}


def references():
    result = {}
    for county, (lat, lon) in REFERENCES.items():
        fits = {}
        for radius in (60, 80, 100, 150):
            f = us.floor(lat, lon, radius)
            fits[str(radius)] = diagnostic(f)
            if radius == 100:
                fits["100_OR"] = diagnostic(
                    us.fitted([s for s in f["stations"] if ":OR:" in s["id"]])
                )
        result[county] = fits
    return result


def ledger(rows):
    cards = {}
    stations = {}
    for v in rows:
        name = crest(v)
        rungs = us.station_ladder(v["lat"], v["lon"], "OR", name)
        if (
            rungs["R0"]["floor_m"] != v["floor_m"]
            or v["tier"] != "unverified"
            or v["passed"]
        ):
            raise ValueError("Reconcile R0 against the gated scan before publication")
        record = {}
        for k, f in rungs.items():
            ids = []
            for station in f["stations"]:
                key = station["id"]
                ids.append(key)
                if key not in stations:
                    point = (
                        us.coop_inventory()[key][1]
                        if key.startswith("USC")
                        else us.inventory()[key][2]
                    )
                    stations[key] = {**station, "point": point}
            record[k] = {**diagnostic(f), "stations": ids}
            if k == "R2":
                record[k]["coop_checked"] = f["coop_checked"]
        cards[v["snowrecon_id"]] = record
    before = Counter(v["tier"] for v in rows)
    changes = {
        tier: {"before": before[tier], "after": before[tier], "change": 0}
        for tier in ("pass", "near", "discretion", "unverified", "fail")
    }
    return {
        "cards": cards,
        "stations": stations,
        "reference_fits": references(),
        "tier_changes": changes,
    }


if __name__ == "__main__":
    rows = json.loads((OUT / "index.json").read_bytes())["rows"]
    result = ledger(rows)
    LEDGER.parent.mkdir(exist_ok=True)
    LEDGER.write_text(json.dumps(result, allow_nan=False, indent=2) + "\n")
    print(result["reference_fits"])
