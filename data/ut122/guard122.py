"""Compare archived routes without changing shared gates or frozen packages."""

from run122 import m, read
import json, subprocess, shapely as sh
from shapely.ops import transform
import grid

PIN = "cfca4d54605a49179c533a87592516c6551b18a9"


def archive(name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_pilot120/" + name + ".json"]
        )
    )


def role(track_m, road_without, road_with, days_without, days_with):
    if track_m > 0:
        return "route"
    if road_without > 1000 >= road_with:
        return "road"
    if days_without < 3 <= days_with:
        return "capacity"
    return "centroid_only"


def check():
    roles, finds = archive("roles"), archive("finds")
    rows = {}
    for k, v in roles.items():
        if not k.startswith("180496"):
            continue
        lot = "18049620101010000"
        a = v[lot]
        r = finds[k]
        s = r["sensitivity"]
        road = s["added_proxy"][lot]
        reason = role(
            a["return_on_lot_m"],
            road["road_without_m"],
            road["road_with_m"],
            a["without_days"],
            s["measurement"]["days"],
        )
        fit = a["remaining_fit"]
        assert reason == "centroid_only" and fit["n"] == 5 and fit["floor_m"] is None
        rows[k] = dict(
            pair=r["original"],
            without_days=a["without_days"],
            return_m=a["without_return_m"],
            role=reason,
            track_m=a["return_on_lot_m"],
            n=fit["n"],
            floor_m=None,
        )
    assert len(rows) == 2
    data = read("docs/snowrecon_us/sweetgrass/sweetgrass.json")
    pair = data["rows"]["base-north"]
    trio = data["rows"]["base-north-west"]
    descent = data["rows"]["base-west"]["descent"]
    line = transform(grid.xy, sh.LineString(descent["polyline"]))
    west = transform(grid.xy, sh.geometry.shape(data["lots"]["west"]["geometry"]))
    length = west.intersection(line).length
    reason = role(length, pair["road_m"], trio["road_m"], pair["days"], trio["days"])
    key = "+".join(sorted(data["lots"][i]["parcel"] for i in trio["lots"]))
    assert reason == "route" and key in finds
    rows[key] = dict(
        role=reason,
        west_descent_m=length,
        descent_drop_m=descent["vertical_m"],
        without_days=pair["days"],
        with_days=trio["days"],
        floor_m=trio["floor_m"],
        return_m=trio["return_m"],
        vertical_m=trio["vertical_m"],
    )
    m.save("controls", dict(revision=PIN, rows=rows))


if __name__ == "__main__":
    check()
