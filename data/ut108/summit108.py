"""Compare only in memory. Export measurements and anonymous checks."""

from refs101 import *
from pathlib import Path

D = Path("data/ut108")
LOTS = ["CD-729", "CD-738", "CD-739"]


def setup():
    geo = get_geo("Summit", LOTS)
    assert set(geo) == set(LOTS)
    write(W / "triple", {i: g.wkb_hex for i, g in geo.items()})
    return geo


def maps(geo):
    zone = sh.union_all(list(geo.values()))
    bounds = transform(project(32612, 4326), zone.buffer(100000)).envelope
    result = {}
    for k, path in [
        ("areas", next((CACHE.parent / "openskimap").glob("78b31b*.geojson"))),
        ("runs", CACHE.parent / "honshu-retry/runs.geojson"),
        ("lifts", CACHE.parent / "honshu-retry/lifts.geojson"),
    ]:
        nearest = {i: float("inf") for i in geo}
        count = 0
        types = defaultdict(int)
        for line in path.open("rb"):
            if not line.startswith(b'{"geometry"') or not re.search(
                rb"\[-11[0123]\.", line
            ):
                continue
            v = json.loads(line.rstrip(b",\r\n"))
            a = v["properties"]
            g = sh.force_2d(sh.geometry.shape(v["geometry"]))
            if not bounds.intersects(g) or (k == "areas" and not g.area):
                continue
            z = transform(project(4326, 32612), sh.make_valid(g))
            if zone.distance(z) > 100000:
                continue
            types[str(a.get("status"))] += 1
            if a.get("status") != "operating":
                continue
            count += 1
            for i, p in geo.items():
                nearest[i] = min(nearest[i], p.distance(z))
        print(k, count, types, nearest, flush=True)
        assert count
        result[k] = dict(count=count, distance_m=nearest)
    return result


def run():
    geo = setup()
    raw = snap()
    tuples = [person(raw[i]) for i in LOTS]
    assert all(map(all, tuples)) and len(set(tuples)) == 1
    print("same complete", flush=True)
    previous = read("data/ut97/review.json")
    irs = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    n, t = tuples[0]
    hits = sum(
        n == normalize(x["NAME"]) or t == " ".join(us72.postal(x) or ()) for x in irs
    )
    result = dict(
        date=str(date.today()),
        same_complete=True,
        irs_rows=len(irs),
        irs_hits=hits,
        refs={},
        lots={},
    )
    for label, a in previous["rule10"]["references"].items():
        if "hits" in a:
            result["refs"][label] = dict(
                records=a["records"],
                complete=a["complete"],
                checks={i: a["hits"][i] for i in LOTS},
            )
    for i in LOTS:
        p = transform(project(32612, 4326), geo[i])
        s = query(SUB, **spatial(p), outFields="Name", returnGeometry="true")
        matches = sum(
            sh.make_valid(geometry(f["geometry"])).intersection(p).area > 0
            for f in s["features"]
            if f.get("geometry")
        )
        assert not matches and not previous["rule10"]["lots"][i]["plat"]
        result["lots"][i] = dict(
            subdivision_hits=matches, flags=previous["lots"]["UT|Summit|" + i]["flags"]
        )
    result["maps"] = maps(geo)
    safe(result)
    write(D / "summit.json", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
