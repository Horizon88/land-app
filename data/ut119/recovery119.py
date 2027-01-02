"""Offline five-station replay. All points are archived footprint centroids."""

import importlib.util as util

spec = util.spec_from_file_location("meter119", "data/ut118/meter118.py")
disk = util.module_from_spec(spec)
spec.loader.exec_module(disk)
from pathlib import Path
from sources119 import read
import snowrecon_us_gates as gates
from unittest.mock import patch
from pyproj import Geod

D = Path("data/ut119")
disk.D = D
disk.W = Path(".west/ut119-scratch")
disk.marker = ".lane-UsaD119"
disk.shared = disk.shared + [Path(".west/ut118-scratch")]
geo = Geod(ellps="WGS84")
wy = read("data/snowrecon_us_wy107/register.json")
ut = [r for r in read("data/ut71/ledger.json.gz") if r.get("fit", {}).get("n") == 5]


def local(key, url):
    return (gates.sl.CACHE / key).read_text()


def fit(point, prior):
    lat, lon = point
    f = gates.floor(lat, lon)
    assert (
        all(f[k] == prior[k] for k in ("n", "r2", "floor_m"))
        and f["n"] == 5
        and not f["floor_m"]
    )
    stations = []
    for km, key, pos in sorted(
        (gates.sl.distance(point, pos), k, pos)
        for k, (_, _, pos) in gates.inventory().items()
    ):
        if gates.annual(key):
            stations.append(
                dict(
                    id=key,
                    ghcn=gates.inventory()[key][0],
                    km=km,
                    bearing_deg=geo.inv(lon, lat, pos[1], pos[0])[0] % 360,
                )
            )
            if len(stations) == 7:
                break
    assert len({s["ghcn"] for s in stations if s["ghcn"].startswith("USS")}) == 7
    assert len(stations) == 7 and stations[5]["km"] > 60
    assert {s["id"] for s in stations[:5]} == {s["id"] for s in f["stations"]}
    return dict(n=f["n"], r2=f["r2"], floor_m=None, stations=stations, centroid=point)


def replay():
    with patch.object(gates.sl, "fetch", local):
        rows = {}
        for r in [wy["prior_near_miss"]] + wy["rows"]:
            f = fit(r["centroid"], r)
            assert f["stations"][5]["km"] == r["sixth"]["km"]
            rows[r["key"]] = f
        disk.save("wy", rows)
        print("WY", len(rows), flush=True)
        utah = {}
        for r in ut:
            k = r["county"] + "|" + r["parcel"]
            f = fit(r["origin"][::-1], r["fit"])
            utah[k] = f
        disk.save("ut", utah)
        print("UT", len(utah))


if __name__ == "__main__":
    if not (D / "disk.json").exists():
        disk.save(
            "disk",
            dict(
                requests=[],
                bytes=0,
                cleanup=[],
                shared=[
                    str(k) if not k.is_absolute() else "~/.cache/snowrecon"
                    for k in disk.shared
                ],
            ),
        )
    disk.cleanup("start")
    replay()
    disk.cleanup("station replay")
