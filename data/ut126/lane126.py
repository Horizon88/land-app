"""Cached Iron connector test and single anonymous Wasatch viewer retry."""

from lane124 import read, util, Path, requests, f, patch
import shapely as sh

spec = util.spec_from_file_location("run126", "data/ut124/lane124.py")
run = util.module_from_spec(spec)
spec.loader.exec_module(run)
m = run.m
m.D = Path("data/ut126")
m.W = Path(".west/ut126-scratch")
m.marker = ".lane-UsaD126"
load = m.load


def connector():
    own = read("data/ut124/ownership.json")["lots"]
    postal = read("data/ut124/postal.json")
    lots = read("data/ut124/cuts.json")
    line = sh.geometry.shape(read("data/ut125/winter.json")["geometry"])
    block = own["D-0316-0319-0000"]["block"]
    assert set(lots) == {
        k for k, v in own.items() if v.get("block") == block and postal[k]
    }
    assert own["D-0318-0001-0000"]["block"] != block
    road = sh.Point(line.coords[-1])
    union = sh.union_all([sh.geometry.shape(v["geometry"]) for v in lots.values()])
    (connected,) = [
        g for g in sh.get_parts(union) if g.covers(sh.Point(line.coords[0]))
    ]
    assert not union.covers(road)
    return dict(
        result="none",
        scope="cached TIGER endpoint",
        lots=sorted(lots),
        components=len(sh.get_parts(union)),
        endpoint_gap_m=road.distance(connected),
        outside_m=line.difference(union).length,
        inside_m=line.intersection(union).length,
        road_m=line.length,
        right="unknown",
        winter="unknown",
    )


def retry():
    url = read("data/ut114/row.json")["viewer"]["url"]
    assert not load("disk")["requests"]
    with run.live():
        try:
            meta = requests.get(url, params=dict(f="json")).json()
            status = "available" if meta.get("fields") else "no layer"
        except (requests.RequestException, ValueError) as error:
            status = type(error).__name__
    m.save("viewer", dict(url=url, status=status, attempts=1))


if __name__ == "__main__":
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
    m.save("iron", connector())
    retry()


def fallback():
    assert load("viewer")["status"] == "ConnectTimeout"
    row = read("data/ut114/row.json")
    assert (
        row["block"] == "ownership_unverified" and row["external"]["mutual_count"] == 2
    )
    return dict(
        anchor="00-0009-9692",
        source="ut114/row.json",
        ownership=row["block"],
        label=None,
        lead=False,
        rule10="unresolved",
        reason="county retry timed out; external LIR join ambiguous",
        layouts=[],
        native_tiles=[],
        replayed=False,
    )
