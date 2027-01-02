"""Baker follow-up. Use the original gates and anonymous county labels."""

from snowrecon_eor_land120 import *
import snowrecon_eor120 as county
import snowrecon_eor_land120 as land
import snowrecon_eor_native120 as native
import snowrecon_eor_routes120 as routes
from itertools import combinations

D = US / "baker122"
W = ROOT / ".west/baker122"
OLD = US / "eor120"
CODE = "41001"
BASE = list(read(OLD / "capacity.json"))


def precheck():
    prev = read(US / "recovery121/summary.json")
    assert prev["leads"] == 0 and all(
        r["upper_deficit_m"] > 5
        for f in ("layouts", "observations")
        for r in read(US / "recovery121" / (f + ".json"))
        if r["result"] == "recovered_floor"
    )
    out = {}
    for k in BASE:
        r = read(OLD / (k + ".json"))
        stop = r["endpoint"]
        f = r["component_fit"]
        assert (
            f["status"] == "qualified"
            and stop["start_m"] >= f["floor_m"]
            and stop["road_m"] <= 1000
        )
        out[k] = dict(
            endpoint=stop,
            fit=f,
            terrain=r["terrain"],
            exposure=r["route"]["exposure"],
            travel=next(x["travel"] for x in read(OLD / "native.json") if x["id"] == k),
        )
    save(D / "precheck.json", dict(prior=prev, sites=out))


def acquire():
    precheck()
    W.mkdir()
    (W / ".lane-baker122").touch()
    save(D / "disk.json", dict(start=df(), requests=[], tiles=[]))
    with patch.multiple(county, D=W, W=W), patch.object(county, "get", meter):
        a = []
        for v, g in county.pages(
            SOURCES[CODE], "Baker polygons", "FID,MapTaxlot", "FID", True
        ):
            if g:
                a.append(
                    [
                        str(v["MapTaxlot"] or "").strip(),
                        sh.make_valid(sh.geometry.shape(g)).wkb_hex,
                    ]
                )
        save(W / CODE, a)
        print(len(a), flush=True)
        save(W / ("compare" + CODE), county.recorded(CODE))
        county.inventory(CODE)


def meter(*args, **kw):
    with patch.object(county, "D", D):
        return original(*args, **kw)


original = county.get
if __name__ == "__main__":
    acquire()


def prepare():
    groups = read(W / "groups41001.json")
    blocks = [next(g for g in groups if k.split("-")[0] in g) for k in BASE]
    keys = set(sum(blocks, []))
    assert all(g in read(OLD / "groups41001.json") for g in blocks)
    raw = read(W / "geometry41001")
    edges = read(W / "contacts41001.json")
    old = read(OLD / "cuts41001.json")
    trees = masks()
    polys = {}
    details = {}
    for k in sorted(keys):
        g = sh.from_wkb(raw[k])
        p, cuts = permitted_footprint(
            g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
        )
        assert abs(p.area - old[k]["area_m2"]) < 0.01
        polys[k] = p
        details[k] = dict(
            area_m2=p.area,
            layers=cuts,
            flags=edges[k]["flags"],
            neighbors=edges[k]["neighbors"],
        )
    for k, r in details.items():
        for j, v in r["neighbors"].items():
            if v["same"] and v["edge_m"] > 0:
                q = polys[j]
                v["retained_m"] = (
                    polys[k].boundary.intersection(q.boundary).length
                    if q.area and polys[k].area
                    else 0
                )
    save(D / "contacts.json", details)
    save(W / "land41001", {k: g.wkb_hex for k, g in polys.items()})
    save(W / "ranking.json", ["-".join(g) for g in blocks])
    import snowrecon_eor_dd120 as dd

    with patch.multiple(dd, W=W, D=W, get=meter):
        dd.compare()
    save(D / "comparison.json", read(W / "comparison.json"))
    for base, group in zip(BASE, blocks):
        for k in group:
            p = polys[k]
            print(
                k,
                round(p.area),
                (
                    tuple(round(x) for x in transform(native.utm, p).bounds)
                    if p.area
                    else "-"
                ),
                [
                    (j, round(y["retained_m"], 1))
                    for j, y in details[k]["neighbors"].items()
                    if "retained_m" in y
                ],
                flush=True,
            )


def role(track_m, road_without, road_with, days_without, days_with):
    if track_m > 0:
        return "route"
    if road_without > 1000 >= road_with:
        return "road"
    if days_without < 3 and days_with > days_without:
        return "capacity"
    return "centroid_only"


def controls():
    import subprocess, json

    pin = "84e233345e30b2fa0522db372a9f9ffa76dab28c"

    def source(key):
        return json.loads(
            subprocess.check_output(
                ["git", "show", pin + ":data/snowrecon_us_pilot120/" + key + ".json"]
            )
        )

    finds = source("finds")
    out = {}
    for key, records in source("roles").items():
        lot = "18049620101010000"
        v = records[lot]
        m = finds[key]["measurement"]
        check = role(
            v["return_on_lot_m"],
            finds[key]["added"][lot]["road_without_m"],
            m["road_m"],
            v["without_days"],
            m["days"],
        )
        assert (
            check == "centroid_only"
            and v["remaining_fit"]["n"] == 5
            and v["remaining_fit"]["floor_m"] is None
        )
        out[key] = dict(
            lot=lot,
            classification=check,
            days=m["days"],
            road_m=m["road_m"],
            without_road_m=finds[key]["added"][lot]["road_without_m"],
            **v
        )
    assert len(out) == 2
    sg = read(US / "sweetgrass/sweetgrass.json")
    a, b = [sg["rows"][k] for k in ("base-north", "base-north-west")]
    polys = [
        sh.geometry.shape(sg["lots"][k]["geometry"]) for k in ("base", "north", "west")
    ]

    def project(g):
        return transform(fs.xy, g)

    paths = {
        k: project(sh.LineString(b[k]["polyline"]))
        .intersection(project(polys[-1]))
        .length
        for k in ("cat", "loop_cat", "return_line", "tracked")
    }
    with patch.object(us.sl, "fetch", offline):
        two, three = [gate.site_fit(sh.union_all(polys[:j])) for j in (2, 3)]
    check = role(sum(paths.values()), a["road_m"], b["road_m"], a["days"], b["days"])
    assert two["floor_m"] == three["floor_m"] == 2236.420707153126
    assert b["return_m"] == 482.558837890625 and b["vertical_m"] == 804.4054647218741
    save(
        D / "guard.json",
        dict(
            pin=pin,
            triples=out,
            sweet_grass=dict(
                lots=sg["card"]["parcel"].split("+"),
                west_track_m=paths,
                classification=check,
                without_days=a["days"],
                days=b["days"],
                without_road_m=a["road_m"],
                road_m=b["road_m"],
                pair=two,
                trio=three,
                return_m=b["return_m"],
                vertical_m=b["vertical_m"],
                status="steep review",
            ),
        ),
    )


def cleanup():
    from snowrecon_extension119 import MARK, remove

    assert (
        W == ROOT / ".west/baker122"
        and not W.is_symlink()
        and (W / ".lane-baker122").is_file()
    )
    assert not list(W.glob("*.tif"))
    d = read(D / "disk.json")
    d["before_cleanup"] = df()
    (W / ".lane-baker122").rename(W / MARK)
    d["freed_bytes"] = remove(W)
    d["after_cleanup"] = df()
    d["total_bytes"] = sum(r["bytes"] for r in d["requests"])
    save(D / "disk.json", d)
