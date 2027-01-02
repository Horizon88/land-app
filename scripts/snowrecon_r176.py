"""Join the exact frozen Run 174 tuple order to the Run 176 results."""

from snowrecon_r176_bounds import *
from snowrecon_r176_fetch import D as SHARED
from shapely.ops import nearest_points


def receipts(plan):
    out = []
    for row in plan["queue"]:
        name = row["key"].replace("/", "-")
        rec = json.loads((SHARED / (name + ".json")).read_bytes())
        assert rec["key"] == row["key"] and rec["http"] == 200
        raw = (SHARED / (name + ".png")).read_bytes()
        assert (
            hashlib.sha256(raw).hexdigest() == rec["sha256"]
            and len(raw) == rec["bytes"]
            and share(raw) == rec["pixels"]
        )
        out.append(rec)
    return out


def roles(j, line):
    route = sh.LineString(line["line"]) if line else None
    return [
        "route" if route and route.intersection(b.p[i]).length > 0 else "none"
        for i in f.members(j)
    ]


def build():
    q, p, a, state, jobs = setup_gap()
    plan = json.load(gzip.open(DOC / "snowrecon_r176_plan.json.gz"))
    log = receipts(plan)
    unavailable = {
        k
        for k, r in plan["inventory"].items()
        if "history" in r and r["status"] != "never requested"
    }
    missing = {int(i): set(keys) & unavailable for i, keys in plan["keys"].items()}
    geom = load("geometry")
    gaps = {int(j): load("gap" + str(j)) for j in np.flatnonzero(state == 5)}
    assert set(geom) == set(np.flatnonzero(state == 4))
    limits = {"inset": 300, "union area": 30000}
    measured = []
    bands = defaultdict(Counter)
    blocked = defaultdict(Counter)
    for index in jobs:
        j = int(index)
        group = f.members(j)
        band = min(plan["bands"][str(i)] for i in group)
        if j in gaps:
            t = gaps[j]
            assert not t.get("validLines")
            t["roles"] = roles(j, t.get("closest"))
            s = "inset" if t["stage"] == "inset" else "native gaps"
            t["outcome"] = s
        else:
            s, v = geom[j]
            needs = set().union(*(missing[i] for i in group))
            assert needs
            if s == "fit":
                s = "missing pins"
                for k in needs:
                    blocked[k]["sets"] += 1
                    blocked[k]["alone"] += int(len(needs) == 1)
                    blocked[k]["band"] = min(band, blocked[k].get("band", band))
            measured.append([j, s, v, limits[s] - v if s in limits else None])
        bands[band][s] += 1
    rows = []
    shapes = {}
    angular = sorted((t["margin"], j) for j, t in gaps.items() if t.get("closest"))[:20]
    spans = sorted((margin, j) for j, s, v, margin in measured if s == "inset")[:20]
    depths = m.depths(set(b.depths))
    for margin, j in angular + spans:
        group = f.members(j)
        members = [b.ids[i] for i in group]
        shapes.update({b.ids[i]: sh.geometry.mapping(b.arr[i]) for i in group})
        z = f.shape(j)
        if j in gaps:
            t = gaps[j]
            if len(rows) < 10:
                assert attempt(j) == {
                    k: v for k, v in t.items() if k not in ("roles", "outcome")
                }
            line = t["closest"]
            origin = sh.Point(line["line"][0])
            _, sample, _ = f.window(*m.lidar.tile_bounds(geo(z), 17))
            height = float(sample(np.array(line["line"][:1]))[0])
            reason = t["stage"]
            actual = t["actual"]
            limit = t["limit"]
            label = "unresolved native gaps"
        else:
            reason, actual = geom[j]
            limit = 300
            assert bound(j) == geom[j]
            ref = b.tree.nearest(z)
            origin = nearest_points(z, b.tree.geometries[ref])[0]
            height = None
            line = None
            label = "inset span fail"
        ref = b.tree.nearest(origin)
        road = origin.distance(b.tree.geometries[ref])
        if line:
            assert abs(road - line["road"]) < 1e-7
        pt = list(geo(origin).coords[0])
        snow = m.snow(
            pt, height, "Shiribeshi" if pt[0] <= 141.6 else "Kamikawa", depths
        )
        rows.append(
            dict(
                id=f"R176-{j}",
                index=j,
                members=members,
                town=" / ".join(
                    sorted({q["towns"][q["lots"][k]["code"]] for k in members})
                ),
                point=pt,
                roles=roles(j, line),
                road=road,
                roadTile=b.refs[ref],
                snow=snow,
                line=line,
                status=label,
                reason=reason,
                actual=actual,
                margin=margin,
                limit=limit,
                replayed=len(rows) < 10,
            )
        )
    travel(rows, [])
    counts = sum(bands.values(), Counter())
    assert sum(counts.values()) == len(jobs)
    write_gz(
        DOC / "snowrecon_r176_ledger.json.gz",
        dict(
            bounds=measured,
            gaps=gaps,
            defaultRole="none",
            pending=sorted(
                [dict(key=k, **v) for k, v in blocked.items()],
                key=lambda r: (r["band"], -r["alone"], -r["sets"], r["key"]),
            ),
        ),
    )
    report = dict(
        rows=rows,
        shapes=shapes,
        counts=counts,
        bands=bands,
        log=log,
        downloadBytes=sum(x["bytes"] for x in log),
        restore="not run: gate closed",
        archiveRequests=0,
        roadRequests=0,
        untestedAtBudget=0,
        passes=0,
        roadReviews=0,
    )
    print(counts, bands, rows[0]["town"], rows[20]["town"], flush=True)
    (DOC / "snowrecon_r176.json").write_text(
        json.dumps(
            inp.stamped(inp.R176, report),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )


if __name__ == "__main__":
    build()
