"""Public ski polygons are a positive signal only. No registry lookup."""

from surface70 import *
from acquire70 import AK
from aff64 import IRS, reference, match, normalize, DAY
from ledger64 import identities, FIELDS
import csv, io, hashlib


def check():
    path = next(
        (Path.home() / ".cache/snowrecon/us").glob(
            "previous-builder*/carson-cache/ski_areas"
        )
    )
    ski = []
    names = set()
    for line in path.open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        f = json.loads(line.rstrip(b",\r\n"))
        a = f["properties"]
        if a.get("status") != "operating":
            continue
        for k in ("operator", "name"):
            if a.get(k):
                names.add(normalize(a[k]))
        if f["geometry"]["type"] in ("Polygon", "MultiPolygon"):
            ski.append(sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"]))))
    out = dict(
        date=DAY,
        source="https://tiles.openskimap.org/geojson/ski_areas.geojson",
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        operating_polygons=len(ski),
    )
    for s, code in [("NV", 32611), ("AK", 3338)]:
        url = IRS.format(s.lower())
        raw = get(url).content
        ref = reference(csv.DictReader(io.StringIO(raw.decode("latin1"))), names)
        assert ref[2] > 0
        lots = read(W / (s + "-blocks"))["lots"]
        checks = {}
        if s == "AK":
            keys = sorted(lots)
            for i in range(0, len(keys), 45):
                batch = keys[i : i + 45]
                d = query(
                    AK["kenai"]["url"],
                    where="PARCEL_ID IN ('" + "','".join(batch) + "')",
                    outFields=FIELDS["kenai"],
                    returnGeometry="false",
                )
                for v in d["features"]:
                    a = v["attributes"]
                    checks[a["PARCEL_ID"]] = match(identities("kenai", a)[1], ref)
            assert set(checks) == set(lots)
        xy = project(4326, code)
        env = sh.box(*sh.total_bounds([g for k, g in parcels(s)])).buffer(5)
        polygons = [transform(xy, g) for g in ski if g.intersects(env)]
        assert polygons
        report = {}
        for n in sorted({r["range"] for r in read(W / (s + "-screen.json"))}):
            for a, g in records(n):
                k = list(a.values())[0]
                if k not in lots:
                    continue
                p = transform(xy, g)
                d = min(p.distance(q) for q in polygons)
                irs = checks.get(k, "owner_fields_missing")
                report[k] = dict(
                    nearest_polygon_m=d,
                    irs=irs,
                    rule10=(
                        "not a lead: resort or club land"
                        if d <= 5 or irs.startswith("match")
                        else "unresolved"
                    ),
                )
        assert set(report) == set(lots)
        out[s] = dict(url=url, selected=ref[2], lots=report)
        print(s, ref[2], Counter(r["rule10"] for r in report.values()), flush=True)
        save(W / "rule10", out)
    save(D / "rule10.json", out)


if __name__ == "__main__":
    check()
