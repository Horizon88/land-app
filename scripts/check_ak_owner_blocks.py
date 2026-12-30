"""Allow only survey metrics, comparison flags and public plot references."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/snowrecon_ak_blocks"
DOC = ROOT / "docs/snowrecon_us/alaska"
FIELDS = {
    "parcels",
    "same_owner",
    "dem",
    "tiles",
    "drop",
    "road_m",
    "steep_max_run_m",
    "pct_ge35",
    "return_m",
    "cat_clear",
    "return_clear",
    "private_road_link",
    "dry_days",
    "reachable_ac",
    "floor_m",
    "capacity_days",
    "terrain_class",
    "failed",
    "steep_review",
    "shortfall_m",
    "site",
}
CARD_FIELDS = {
    "cat",
    "descent",
    "road_link",
    "snowrecon_id",
    "parcel",
    "geometry",
    "lat",
    "lon",
    "m2",
    "area",
    "tier",
    "passed",
    "binding_gate",
    "ak_validation",
    "ownership",
    "strips",
    "basis",
}


def load(f):
    return json.loads(f.read_bytes())


def check():
    assert load(OUT / "meter.json")["downloaded_bytes"] <= 2**31
    products = load(OUT / "products.json")
    for tile in products["ifsar5"].values():
        assert tile["Category"] == 1 and tile["DEM_Type"] == 1
        assert "DSM" not in (tile["Name"] + tile["title"]).upper()
    count = 0
    for b in ["anchorage", "valdez", "matsu", "kenai", "fairbanks"]:
        d = load(OUT / b / "report.json")
        deck = load(DOC / f"blocks-{b}.json")
        for k, v in d["lots"].items():
            assert k.isdigit() and set(v) == {"status", "area_m2", "overlap"}
        for v in d["blocks"]:
            assert (
                set(v) == {"id", "parcels", "same_owner"}
                and type(v["same_owner"]) is bool
            )
            assert type(v["id"]) is int and set(v["parcels"]) <= d["lots"].keys()
        for row in d["layouts"]:
            assert set(row) == FIELDS or set(row) == {
                "site",
                "area_m2",
                "parcels",
                "same_owner",
                "reason",
            }
            assert all(
                d["lots"][k]["status"]
                in ("private", "private_proxy", "native_corporation")
                for k in row["parcels"]
            )
            if "dem" in row:
                assert row["dem"] in ("lidar", "ifsar5") and row["tiles"]
                for tile in row["tiles"]:
                    if row["dem"] == "ifsar5":
                        assert str(tile) in products["ifsar5"]
                    elif b == "anchorage":
                        assert re.fullmatch(r"\d+(?:_\d+){3}", tile)
                    else:
                        name, x, y = tile.split(":")
                        assert (
                            name.endswith("_dtm")
                            and name in products["dggs"]
                            and x.isdigit()
                            and y.isdigit()
                        )
                assert row["floor_m"] is None and row["capacity_days"] is None
        for row in deck["rows"]:
            assert set(row) == FIELDS | CARD_FIELDS
            assert (
                row["tier"] == "unverified"
                and row["passed"] is False
                and row["ak_validation"] == "not_validated"
            )
            assert row["cat_clear"] and row["return_clear"]
            assert row["parcel"].split(" + ") == row["snowrecon_id"].split("-")[2:]
            count += 1
        for payload in (deck, d):
            assert not re.search(
                r"@|https?:|owner_name|owner1|owner2|address|situs|mailing|owner_hash",
                json.dumps(payload),
                re.IGNORECASE,
            )
    print("Checked Alaska block cards", count)


if __name__ == "__main__":
    check()
