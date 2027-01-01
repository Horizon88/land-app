"""Evidence-only follow-up. No raw identity records written."""

import sys, json, itertools, hashlib
from unittest.mock import patch
from snowrecon_live89 import (
    b,
    v,
    n,
    idaho,
    sh,
    transform,
    read,
    save,
    US,
    ROOT,
    edge,
    gate,
    day,
    rb,
    s,
)
import snowrecon_live89 as l
from snowrecon_mt_private91 import a

BASE = ROOT / ".west/site93"
OUT = US / "site93"
field = read(US / "site91/field.json")
park = field["layouts"]["MT-3BBE9583D6E95D5A"]
pair = park["lots"]
sg = s.close["layouts"]
grass = sorted(set(sg["base-north-west"]["lots"] + sg["base-east"]["lots"]))


def start(k="park"):
    OUT.mkdir(exist_ok=True)
    l.BASE = BASE
    l.setup(k)
    a.e.guard = l.guard
    return l.W


def madison():
    start("land")
    import snowrecon_site91 as prev

    with patch.object(prev, "BASE", BASE), patch.object(prev, "OUT", OUT):
        prev.run(prev.land)


def lots():
    w = start()
    ids = [x["pid"] for x in field["ledger"].values() if x["block"] == 22] + [
        "49052028401050000"
    ]
    with patch.object(b.prev, "scope", lambda: {"MT-Park": ids}), patch.object(
        b.prev, "ladder", lambda f: {}
    ):
        b.prev.roots()
    g = read(w / "base")
    assert len({x["block"] for x in g.values()}) == 1 and all(
        x["block"] for x in g.values()
    )
    save(w / "MT.geo", g)
    save(w / "WY.geo", {})
    save(w / "active", sorted(g))
    b.prev.b.rings()
    b.layer()
    b.layouts()


def land():
    w = start()
    ids = [x["pid"] for x in read(w / "base").values()]
    with patch.object(l, "ids", ids), patch.object(l, "BASE", BASE / "county"):
        l.screen()
        data = read(l.W / "operating")
        attrs = a.post(
            "MT",
            where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
            outFields="PARCELID,CertificateOfSurvey,Subdivision",
            returnGeometry="false",
        )["features"]
        for f in attrs:
            x = f["attributes"]
            data["ledger"][x["PARCELID"]].update(
                cos=bool(x.get("CertificateOfSurvey")),
                subdivision=bool(x.get("Subdivision")),
            )
        save(OUT / "park-land.json", data)


def plans():
    w = start()
    ledger = read(w / "ledger")
    src = read(w / "MT.geo")
    assert all(x["permitted"] for x in ledger.values())
    graph = {
        i: {j for j, v in x["neighbours"].items() if v["reason"] == "same block"}
        for i, x in ledger.items()
    }
    assert set.union(*graph.values()) == set(ledger)
    polygons = {i: sh.from_wkb(a.land("MT", i)["private"]) for i in ledger}
    rows = {}
    shapes = {}
    skip = {}
    for size in range(1, 6):
        for ids in itertools.combinations(sorted(ledger), size):
            key = b.key([ledger[i]["pid"] for i in ids])
            q = {ids[0]}
            for _ in ids:
                q.update(set.union(*(graph[i] for i in q)) & set(ids))
            if len(q) < size:
                skip[key] = "no connected chain"
                continue
            p = sh.union_all([polygons[i] for i in ids])
            part = max(sh.get_parts(p), key=lambda g: g.area)
            if not all(part.intersection(polygons[i]).area > 0 for i in ids):
                skip[key] = "disconnected after clipping"
                continue
            fit = b.prev.fit(part)
            rows[key] = dict(
                lots=key.split("+"),
                objects=ids,
                county="park",
                extension=False,
                fit=fit,
            )
            shapes[key] = sh.geometry.mapping(transform(edge.ll, part))
    print(len(rows), len(skip), flush=True)
    save(w / "plans", rows)
    save(w / "shapes79", shapes)
    save(w / "skipped", skip)
    save(
        w / "jobs",
        {
            "park": n.row(
                "park", transform(edge.ll, sh.union_all(list(polygons.values())))
            )
        },
    )


def native():
    w = start()
    a.e.setup()
    n.audit.guard = l.guard
    n.audit.metadata(read(w / "jobs")["park"])
    urls = read(w / "park.json")
    assert urls and all("Phase6" not in url and "QL2" not in url for url in urls)
    # Use the original pair's product priority for overlaps.
    prior = field["grids"]["grid-22"]["info"]
    save(
        w / "park.json",
        list(dict.fromkeys([v["url"] for v in prior["windows"]] + urls)),
    )
    if not (w / "park.identity").exists():
        b.window("park")
    tests = read(w / "park.identity")
    assert tests and all(x["resolution_m"] == 1 and x["different"] == 0 for x in tests)
    print(read(w / "park.info")["missing"], flush=True)


def replay():
    w = start()
    (w / "results").mkdir(exist_ok=True)
    shapes = read(w / "shapes79")
    for k, x in read(w / "plans").items():
        if x["fit"]["status"] != "qualified":
            continue
        l.guard()
        idaho.b.replay((k, x, shapes[k]))
    b.exposure()
    save(w / "shapes", shapes)
    b.travel()


def publish():
    import numpy as np

    w = start()
    old = field["grids"]["grid-22"]["info"]
    info = read(w / "park.info")
    x, y, X, Y = info["bounds"]
    u, v0, U, V = old["bounds"]
    z = np.load(w / "park.npy", mmap_mode="r")
    subset = hashlib.sha256(z[Y - V : Y - v0, u - x : U - x].tobytes()).hexdigest()
    assert subset == old["sha256"]
    tests = read(w / "park.identity")
    assert (
        not info["missing"]
        and tests
        and all(
            t["valid"] and t["resolution_m"] == 1 and not t["different"] for t in tests
        )
    )
    rows = read(w / "plans")
    shapes = read(w / "shapes79")
    ledger = read(w / "ledger")
    land = read(OUT / "park-land.json")["ledger"]
    operating = read(OUT / "park-control.json")["checks"]
    zones = read(OUT / "zoning.json")
    exposure = read(w / "exposure")
    travel = read(w / "travel")
    key = b.key(pair)
    original = n.audit.analyse

    def capture(*args):
        r = original(*args)
        save(OUT / "routes.json", {i: r[i] for i in ["cat", "return_line"]})
        return r

    if not (OUT / "routes.json").exists():
        with patch.object(n.audit, "analyse", capture):
            idaho.b.replay(("route-proof", rows[key], shapes[key]))
    assert read(w / "results/route-proof") == read(w / "results" / key)
    handoff = dict(
        lots=pair,
        recorded_class=sorted({land[i]["recorded_class"] for i in pair}),
        group_count=len({land[i]["group"] for i in pair}),
        rule10="unresolved",
        deed="unknown",
        sale="unknown",
        winter="partly plowed · legal access unknown",
        exchange="unknown",
        easement_terms="unknown",
        title="park-title.json",
        approach="roads.json",
        travel=travel[key],
        contacted=False,
    )
    save(OUT / "handoff.json", handoff)
    for k, row in rows.items():
        r = read(w / "results" / k)
        assert not r["missing"]
        ids = row["lots"]
        excluded = any(
            land[i]["land"] == gate.EXCLUDED
            or land[i]["full_tuple_match"]
            or land[i]["yc_full_tuple"]
            or operating[i]["full_match"]
            for i in ids
        )
        layers = [ledger[i]["sources"] for i in row["objects"]]
        row.update(
            land=gate.EXCLUDED if excluded else "unresolved",
            same_owner=len({land[i]["group"] for i in ids}) == 1,
            connected=True,
            boundary_holds=not all(a.m.permitted(x) for x in layers),
            native_1m=True,
            cat_clear=r["cat_clear"],
            return_line_clear=r["return_line_clear"],
            shortfall_m=150 - r["return_m"],
            measurement={i: j for i, j in r.items() if i not in ("status", "line")},
            line=r["line"],
            exposure=exposure.get(k),
            travel=travel[k],
            handoff=k == key,
            unresolved_step="Check parent and principal control, county use rights and official operating boundaries.",
            flags={
                i: dict(
                    built=land[i]["built"],
                    high_value=land[i]["high_value"],
                    subdivision=zones["subdivisions"]["hits"][i],
                )
                for i in ids
            },
            promote=False,
            claim=False,
        )
        row["comparison"] = gate.decision(
            b.raw_inputs(r),
            row["fit"],
            native_verified=True,
            lots=layers,
            cat_clear=r["cat_clear"],
            descent_clear=r["return_line_clear"],
            land=row["land"],
        )
        row["criteria"] = idaho.b.criteria(row)
        row["queue"] = idaho.b.verdict(row)
        row["at_pair_floor_m"] = (
            r["vertical_m"] + row["fit"]["floor_m"] - rows[key]["fit"]["floor_m"]
            if r["vertical_m"] > 0
            else None
        )
    assert (
        all(x["shortfall_m"] > 0 for x in rows.values())
        and rows[key]["queue"] == "discretion_candidate"
    )
    assert rows[key]["measurement"]["gates"] == park["measurement"]["gates"]
    save(
        OUT / "park.json",
        dict(
            date=day,
            pair=key,
            decision="discretion_final",
            shortfall_m=rows[key]["shortfall_m"],
            grid=info,
            identity=tests,
            original_window_sha256=subset,
            ledger=ledger,
            skipped=read(w / "skipped"),
            layouts=dict(
                sorted(
                    rows.items(),
                    key=lambda kv: (
                        kv[1]["land"] == gate.EXCLUDED,
                        kv[0] != key,
                        kv[1]["shortfall_m"],
                        len(kv[1]["lots"]),
                    ),
                )
            ),
        ),
    )


def stats():
    logs = {}
    for f in BASE.rglob("samples"):
        samples = list(map(int, f.read_text().split()))
        amount = int((f.parent / "bytes").read_text())
        assert min(samples) >= 6 * 2**30 and amount <= 2**31
        logs[str(f.parent.relative_to(BASE))] = dict(
            samples=len(samples), minimum_bytes=min(samples), reserved_bytes=amount
        )
    save(OUT / "disk.json", dict(guard=6 * 2**30, limit=2**31, runs=logs))


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
