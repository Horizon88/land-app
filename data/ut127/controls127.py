"""Distinguish the #792 selected-route floor guard from the alternate west descent."""

from lane127 import *
import guard122


def run_controls():
    with patch.object(guard122, "m", m):
        guard122.check()
    book = load("controls")
    a = read("docs/snowrecon_us/sweetgrass/sweetgrass.json")
    trio = a["rows"]["base-north-west"]
    pair = a["rows"]["base-north"]
    key = "+".join(sorted(a["lots"][i]["parcel"] for i in trio["lots"]))
    row = book["rows"][key]
    row["alternate_descent_role"] = row.pop("role")
    g = f.sh.geometry.shape(a["lots"]["west"]["geometry"])
    lengths = [
        g.intersection(f.sh.LineString(trio[i]["polyline"])).length
        for i in ["cat", "return_line"]
    ]
    assert lengths == [0, 0] and pair["floor_m"] == trio["floor_m"]
    row["role"] = guard122.role(
        sum(lengths), pair["road_m"], trio["road_m"], pair["days"], trio["days"]
    )
    row["selected_west_m"] = lengths
    assert row["role"] == "centroid_only"
    m.save("controls", book)


if __name__ == "__main__":
    run_controls()
