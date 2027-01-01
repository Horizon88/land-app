"""Madison site review. Keep cadastral identity comparisons in memory."""

import sys, shutil
from unittest.mock import patch
import snowrecon_live89 as l
from snowrecon_live89 import US, ROOT, read, save, b, n, gate, edge, sh, transform

OLD = l.OUT
OUT = US / "site91"
BASE = ROOT / ".west/site91"
parent = read(OLD / "review.json")
# Preserve the original neighbour/travel footprint without ranking by fitted height.
reference_lot = "25069429101010000"


def sensitivity():
    core = read(OUT / "subsets.json")["+".join(sorted(l.prior["parent"]["lots"]))]
    floor = core["fit"]["floor_m"]
    top = floor + core["measurement"]["vertical_m"]
    comparisons = {}
    for i, x in parent["rows"].items():
        peak = x["fit"]["floor_m"] + x["measurement"]["vertical_m"]
        comparisons[i] = dict(
            top_m=peak,
            added_height_m=peak - top,
            at_core_floor_m=peak - floor,
            floor_drop_m=floor - x["fit"]["floor_m"],
            fit_only=abs(peak - top) < 1e-6 and x["fit"]["floor_m"] < floor,
        )
    return comparisons


def update():
    d = read(OUT / "site.json")
    d.pop("best", None)
    d.update(reference_lot=reference_lot, sensitivity=sensitivity())
    save(OUT / "site.json", d)


def run(fn):
    with patch.object(l, "BASE", BASE), patch.object(l, "OUT", OUT):
        OUT.mkdir(exist_ok=True)
        fn()


def land():
    l.setup("land")
    tuples = []
    original = l.idaho.reference

    def compare(item):
        stats, pairs = original(item)
        tuples.extend([p for p in pairs if all(p)])
        return stats, pairs

    with patch.object(l.idaho, "reference", compare):
        l.screen()
    features = b.fetchlots(l.ids)
    matches = {}
    for f in features:
        a = f["properties"]
        name, mail = l.idaho.identity("MT", a)
        matches[a["PARCELID"]] = dict(
            entity=any(name == x for x, y in tuples),
            mail_only=any(mail == y and name != x for x, y in tuples),
            tuple_match=(name, mail) in tuples,
        )
    save(
        OUT / "indirect.json",
        dict(
            checked=l.day,
            checks=matches,
            principal="unknown",
            agent="unknown",
            parent="unknown · MT SOS 403 per plan",
            reference_tuples=len(tuples),
        ),
    )
    l.setup("county")
    shutil.copy(BASE / "land/operating", BASE / "land/current")
    for filename, src in [
        (
            "cos",
            {
                k: {a: x[a] for a in ["cos", "subdivision", "resort_text"]}
                for k, x in read(OLD / "screen.json")["ledger"].items()
            },
        ),
        (
            "sub",
            dict(
                source=read(OLD / "screen.json")["subdivision_source"],
                hits={
                    k: x["county_subdivision"]
                    for k, x in read(OLD / "screen.json")["ledger"].items()
                },
            ),
        ),
    ]:
        save(l.W / filename, src)
    l.setup("osm")
    save(l.W / "checks.json", read(OLD / "screen.json")["osm"])
    l.require_land_screen(l.combine())


def routes():
    l.setup("fse")
    if not (l.W / "plans").exists():
        l.boundaries()
    if (OUT / "routes.json").exists():
        return
    for i in parent["rows"]:
        (l.W / "results" / i).unlink(missing_ok=True)
    original = n.audit.analyse
    raw = []

    def capture(*args):
        d = original(*args)
        raw.append({k: d[k] for k in ["cat", "return_line"]})
        return d

    with patch.object(n.audit, "analyse", capture):
        l.native()
    plans = read(l.W / "plans")
    assert len(raw) == len(plans)
    for k, x in zip(plans, raw):
        assert (
            list(map(list, x["return_line"]["polyline"]))
            == parent["rows"][k]["return_line"]
        )
        assert x["cat"]["polyline"]
    save(OUT / "routes.json", dict(zip(plans, raw)))


def neighbours():
    l.setup("rings")
    g = {}
    for f in b.fetchlots(parent["rows"][reference_lot]["lots"]):
        a = f["properties"]
        g[str(a["OBJECTID"])] = dict(
            pid=a["PARCELID"],
            original=edge.polygon(
                transform(edge.xy, sh.geometry.shape(f["geometry"]))
            ).wkb_hex,
        )
    save(l.W / "MT.geo", g)
    save(l.W / "WY.geo", {})
    b.prev.b.rings()
    rows = {}
    for i, x in g.items():
        rows[x["pid"]] = {
            j: dict(
                parcel=v["pid"],
                boundary=v["contact"],
                same_block=v["same_block"],
                reason=v["reason"],
            )
            for j, v in read(l.W / "MT.work" / (i + ".ring")).items()
            if j != i
        }
    save(OUT / "neighbours.json", rows)


def mvum():
    import requests

    l.setup("mvum")
    url = "https://data.fs.usda.gov/geodata/edw/edw_resources/shp/S_USA.MVUMRoad.zip"
    rec = dict(source=url, date=l.day, status="unknown")
    try:
        l.guard()
        with requests.get(url, stream=True, timeout=35) as r:
            rec["http"] = r.status_code
            r.raise_for_status()
            with (l.W / "roads.zip").open("wb") as f:
                for data in r.iter_content(2**18):
                    n.locked_reserve(len(data))
                    f.write(data)
        import fiona

        with fiona.open("zip://" + str(l.W / "roads.zip")) as src:
            from pyproj import Transformer

            tip = next(iter(parent["rows"].values()))["return_line"][-1]
            p = transform(
                Transformer.from_crs(4326, src.crs, always_xy=True).transform,
                sh.Point(tip),
            )
            rec.update(crs=str(src.crs), bbox=src.bounds, status="downloaded")
    except Exception as exc:
        rec["error"] = type(exc).__name__
    save(OUT / "mvum.json", rec)


def subsets():
    import itertools

    l.setup("fse")
    rows = {}
    ledger = read(l.W / "ledger")
    assert read(l.W / "grid.info")["sha256"] == parent["grid"]["sha256"]
    footprint = {i: sh.from_wkb(l.v.a.land("MT", i)["private"]) for i in ledger}
    for size in range(1, 5):
        for group in sorted(
            {
                g
                for r in parent["rows"].values()
                for g in itertools.combinations(sorted(r["lots"]), size)
                if "25069419101010000" in g
            }
        ):
            k = "+".join(group)
            p = sh.union_all([footprint[i] for i in group])
            if p.geom_type != "Polygon":
                rows[k] = dict(reason="disconnected after clipping")
                continue
            q = transform(edge.ll, p)
            fit = gate.site_fit(q)
            row = rows[k] = dict(fit=fit, reason=fit["status"])
            if fit["status"] != "qualified":
                continue
            plan = dict(lots=group, county="grid", extension=False, fit=fit)
            l.idaho.b.replay((k, plan, sh.geometry.mapping(q)))
            x = read(l.W / "results" / k)
            row.update(
                measurement=x,
                reason=gate.decision(
                    b.raw_inputs(x),
                    fit,
                    native_verified=True,
                    lots=[ledger[i] for i in group],
                    cat_clear=x["cat_clear"],
                    descent_clear=x["return_line_clear"],
                    land="unresolved",
                ),
            )
            save(OUT / "subsets.json", rows)
    save(OUT / "subsets.json", rows)


def compare():
    from pyproj import Transformer

    l.setup("fse")
    _, _, roads = l.idaho.b.grid("grid")
    fwd = Transformer.from_crs(4326, 32612, always_xy=True).transform
    geom = read(l.W / "shapes79")[reference_lot]
    d = n.access.build(
        ROOT.home() / ".cache/snowrecon/story/access",
        [("audit", [[reference_lot, None, None, geom]])],
    )
    travel = n.travel(d, reference_lot)
    results = read(OUT / "routes.json")
    tip = transform(
        fwd, sh.Point(results[reference_lot]["return_line"]["polyline"][-1])
    )
    neighbours = read(OUT / "neighbours.json")
    external = {
        j: t
        for x in neighbours.values()
        for j, t in x.items()
        if t["parcel"] not in neighbours
    }
    query = [
        j
        for j, t in external.items()
        if any(
            row.get(j, {}).get("reason") == "same block" for row in neighbours.values()
        )
    ]
    reach = {}
    for i, pid, kind, token, pub, g in l.v.a.getlots("MT", query):
        p = transform(fwd, sh.make_valid(sh.geometry.shape(g)))
        reach[pid] = dict(
            gap_to_return_base_m=p.distance(tip),
            intersects_road_sample=p.intersects(roads),
            remaining_slots=0,
        )
    for group in neighbours.values():
        for x in group.values():
            y = x["boundary"]
            y.setdefault(
                "kind",
                (
                    "overlap"
                    if y["overlap_m2"]
                    else (
                        "shared edge"
                        if y["shared_m"]
                        else "corner" if not y["gap_m"] else "gap"
                    )
                ),
            )
    save(OUT / "neighbours.json", neighbours)
    for i, x in parent["rows"].items():
        result = read(l.W / "results" / i)
        assert all(result[k] == val for k, val in x["measurement"].items())
    save(
        OUT / "site.json",
        dict(
            reference_lot=reference_lot,
            sensitivity=sensitivity(),
            travel=travel,
            reference="#626 pending89/review.json",
            reach=reach,
            external_count=len(external),
            identity=read(l.W / "grid.identity"),
            max_overlap_m=max(
                max(t["depth_m"], t["width_m"])
                for v in parent["ledger"].values()
                for t in v.values()
            ),
            layouts={
                i: dict(
                    lots=x["lots"],
                    fit=x["fit"],
                    terrain=x["status"],
                    exposure=x["exposure"],
                    easement=x["easement"],
                    measurements={
                        k: v
                        for k, v in x["measurement"].items()
                        if k not in ["status", "gates"]
                    },
                    rule10="unresolved",
                )
                for i, x in parent["rows"].items()
            },
        ),
    )


def gaps():
    l.gaps()
    l.retry()
    closure()


def closure():
    g = read(OUT / "gaps.json")
    assert g["http"] == g["refetch"]["status"] == 404
    g.update(
        accounted=2775,
        inventory=2787,
        border_status="pending_final (404 ×2; TNM index " + g["checked"] + ")",
    )
    save(OUT / "gaps.json", g)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        run(globals()[arg])
