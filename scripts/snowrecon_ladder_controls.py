"""Build the diagnostic station control report from the original #161 control cache."""

import json
import sys
from collections import defaultdict
from pathlib import Path

import snowrecon_us_gates as us

OUT = us.ROOT / "data/snowrecon_ladder_controls.json"
SITES = {
    "Discovery Basin": ("MT", "flint-creek"),
    "Lost Trail": ("MT", "bitterroot"),
    "Montana Snowbowl": ("MT", "rattlesnake"),
    "Tamarack": ("ID", "west-mountains"),
    "Brundage": ("ID", "west-mountains"),
    "Grand Targhee": ("WY", "tetons"),
}


def report(terrains):
    calibration = json.loads(
        (us.ROOT / "data/snowrecon_us_calibration.json").read_bytes()
    )
    data = {}
    # Town reference for the radius comparisons. Keep the legacy regional anchor untouched.
    points = {"McCall": (44.911, -116.098, "ID", "west-mountains")}
    for name, v in calibration["controls"].items():
        points[name] = (v["lat"], v["lon"], *SITES[name])
    for name, (lat, lon, state, crest) in points.items():
        fits = us.station_ladder(lat, lon, state, crest)
        for rung, f in fits.items():
            if name == "McCall":
                if f["floor_m"] is None or abs(f["floor_m"] - us.sl.ANCHOR) > f["se_m"]:
                    raise ValueError((name, rung))
                continue
            metrics = us.above_floor(terrains[name], f)
            tier = us.floor_test({**metrics, "se_m": f["se_m"]})[1]
            if tier == "fail":
                raise ValueError((name, rung, "control regression"))
            if rung == "R0":
                v = calibration["controls"][name]
                if tier != v["floor_tier"] or f["floor_m"] != v["floor_m"]:
                    raise ValueError(name)
            f.update(metrics, floor_tier=tier)
        data[name] = {
            "lat": lat,
            "lon": lon,
            "state": state,
            "crest": crest,
            "rungs": fits,
        }
    return data


def build(cache):
    inputs = defaultdict(dict)
    terrain = {
        name: us.control_terrain(cache, p, inputs)
        for name, _, p in us.outlines(cache, inputs)
    }
    if (
        inputs
        != json.loads((us.ROOT / "data/snowrecon_us_calibration.json").read_bytes())[
            "control_inputs"
        ]
    ):
        raise ValueError("Control sources changed")
    data = us.stamped("data/snowrecon_ladder_controls.json", report(terrain))
    OUT.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
