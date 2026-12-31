"""Offline AK-0b replay. No inventory refresh or terrain discovery."""

from pathlib import Path
import json
import snowrecon_ak_snowfit as ak

D = Path(__file__).parent
A = Path("docs/snowrecon_us/alaska")
BOROUGHS = ["anchorage", "kenai", "fairbanks", "matsu", "valdez"]


def read(p):
    return json.loads(Path(p).read_text())


def save(p, d):
    Path(p).write_text(json.dumps(d, indent=2, allow_nan=False) + "\n")


def rows(b):
    return read(A / f"blocks-{b}.json")["rows"]


def qualify(n, r2):
    return n >= 6 and r2 is not None and r2 >= 0.4


def compute():
    base = read("data/snowrecon_us_ak_snowfit.json")
    result = read("data/snowrecon_us_ak_snowfit_2.json")
    locations = {s["id"]: s for s in base["stations"]}
    stations = [
        {**locations[s["id"]], **s} for s in result["stations"] if s["eligible"]
    ]
    assert len(stations) == 37 and all(
        s["source"] == "ghcn" and s["ghcn_id"].startswith("USS") for s in stations
    )
    assert ak.us.CFG["radius_km"] == 60
    cells = base["regions"]["Southcentral"]["cells"]
    fits = {i: ak.local(stations, c["lat"], c["lon"]) for i, c in enumerate(cells)}
    qualified = [i for i, f in fits.items() if f["floor_m"] is not None]
    assert (
        qualified == result["after"]["Southcentral"]["qualified_cells"]
        and len(qualified) == 9
    )
    out = {}
    for b in BOROUGHS:
        for r in rows(b):
            f = ak.local(stations, r["lat"], r["lon"])
            ok = qualify(f["n"], f["r2"]) and f["floor_m"] is not None
            out[r["snowrecon_id"]] = dict(
                centroid=[r["lon"], r["lat"]],
                n=f["n"],
                r2=f["r2"],
                stations=f["stations"],
                floor_m=f["floor_m"] if ok else None,
                status="R0" if ok else "no_R0_floor",
                same_station_fit=[
                    i
                    for i in qualified
                    if set(fits[i]["stations"]) == set(f["stations"])
                ],
                at_grid_point=[
                    i
                    for i in qualified
                    if (cells[i]["lat"], cells[i]["lon"]) == (r["lat"], r["lon"])
                ],
            )
    return dict(
        source="AK-0b",
        ghcn={r["id"]: r["ghcn_id"] for r in stations},
        qualified=qualified,
        sites=out,
    )


if __name__ == "__main__":
    save(D / "floors.json", compute())
