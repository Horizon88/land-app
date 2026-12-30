"""Public Wyoming diagnostics contain station codes and parcel geometry only."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT):
    data = json.loads((root / "data/snowrecon_us_wy_snow_evidence.json").read_bytes())
    cards = json.loads(
        (root / "docs/snowrecon_us/wyoming/snow-evidence.json").read_bytes()
    )
    if len(data["sites"]) != 6 or len(cards["rows"]) != 6:
        raise ValueError("Missing Wyoming snow sites")
    for s, card in zip(data["sites"], cards["rows"]):
        if not all(re.fullmatch("[0-9]{14}", k) for k in s["ids"]) or card[
            "parcel"
        ] != " + ".join(s["ids"]):
            raise ValueError("Wyoming parcel identifier")
        if any(
            set(g) != {"type", "coordinates"}
            for g in [card["geometry"], *card["parcels"]]
        ):
            raise ValueError("Unexpected parcel properties")
        if s["ownership_class"] != "private screen proxy" or card["area"] not in (
            "Natrona, WY",
            "Fremont, WY",
            "Converse, WY",
        ):
            raise ValueError("Wyoming class")
    for k, s in data["stations"].items():
        if (
            not re.fullmatch(r"US[1CSW][A-Z0-9]{8}", k)
            or k != s["id"]
            or set(s)
            != {
                "id",
                "network",
                "lat",
                "lon",
                "elev_m",
                "period",
                "years",
                "complete_seasons",
                "snow_days",
                "median_max_cm",
                "fit_sample",
                "daily_sha256",
            }
        ):
            raise ValueError("Unexpected NOAA station data")
    if re.search(
        r'"(?:tier|passed|owner|[^"]*(?:address|situs|mailing|deed|registry|account|name)[^"]*)"\s*:',
        json.dumps([data, cards]),
        re.IGNORECASE,
    ):
        raise ValueError("Unexpected Wyoming field")
    print("Checked Wyoming snow evidence", len(data["stations"]), "stations")


if __name__ == "__main__":
    check()
