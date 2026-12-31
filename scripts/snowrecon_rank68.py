"""Frozen western ranks 441–520. Keep county comparisons in memory."""

import gzip, json, os, itertools
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import snowrecon_rank66 as prev
from snowrecon_rank66 import h, n, nw, e, base, read, save, sh, old

W = Path(os.environ.get("INLAND_WORK", "/tmp/sr68"))
OUT = e.D / "snowrecon_us_rank68"
R = {x["rank"]: x for x in read(OUT / "ranking.json")["sites"]}
OB = [451, 478]


def config():
    prev.W = W
    prev.config()


def state(i):
    if i in OB:
        return R[i]["id"].split("-")[1]
    with patch.object(old, "R", R):
        return old.state_for(i)


def ledger(i):
    path = e.DOC / "owner-blocks/west" / state(i).lower() / "ledger.json.gz"
    with gzip.open(path) as f:
        data = json.load(f)
    x = next(x for x in data["layouts"] if set(x["lots"]) == set(R[i]["lots"]))
    c = next(c for c in data["clusters"] if c["key"] == x["cluster"])
    return dict(
        source=str(path.relative_to(e.D.parent)), cluster=c["key"], lots=c["lots"], exact=x["lots"]
    )


def row(i):
    if i == 451:
        path = "lidar-id-south-nv"
    elif i == 478:
        path = "owner-blocks/west/wa/layouts"
    elif R[i]["id"].startswith("NV-SHADOW"):
        path = "../nevada/terrain_shadow"
    elif state(i) == "NV":
        path = "../nevada/index"
    else:
        path = R[i]["tab"] + "/index"
    return next(x for x in read(e.DOC / (path + ".json"))["rows"] if x["snowrecon_id"] == R[i]["id"])


def parent(i):
    if i == 451 and (W / "451/geo").exists():
        geo = read(W / "451/geo")
        return sh.union_all([sh.geometry.shape(geo[j]) for j in R[i]["lots"]])
    return sh.geometry.shape(row(i)["geometry"])


def first():
    config()
    for i in OB:
        save(h.folder(i) / "prior", ledger(i))
    if not (h.folder(478) / "dem").exists():
        with patch.object(prev, "parent", parent):
            prev.tnm([478])
    w = h.folder(478)
    for key, pad, dataset in [
        ("lpc", 0.002, "Lidar Point Cloud (LPC)"),
        ("control", 0.08, "Digital Elevation Model (DEM) 1 meter"),
    ]:
        if not (w / key).exists():
            bbox = ",".join(map(str, parent(478).buffer(pad).bounds))
            data = nw.fetch(w, nw.TNM, dict(bbox=bbox, datasets=dataset, max=500))
            assert data["total"] == len(data["items"])
            save(w / key, data)
    w = h.folder(451)
    ids = R[451]["lots"]
    raw = list(
        nw.query(
            w,
            n.w.URLS["ID-Adams"],
            "PARCEL_ID",
            where="PARCEL_ID IN (" + ",".join(repr(x) for x in ids) + ")",
        )
    )
    assert {a["PARCEL_ID"] for a, g in raw} == set(ids)
    save(
        w / "geo",
        {j: sh.geometry.mapping(sh.union_all([g for a, g in raw if a["PARCEL_ID"] == j])) for j in ids},
    )


def floors():
    config()
    for i in OB + [j for j in R if j not in OB]:
        p = parent(i).centroid
        f = base.fit(p.y, p.x)
        save(h.folder(i) / "fit", f)
        print(i, f["n"], f["r2"], f["floor_m"], flush=True)


FLOOR = [451, 478, 446, 449, 483, 496]


@contextmanager
def context():
    config()
    with patch.multiple(prev, R=R, parent=parent, state_for=state, FLOOR=FLOOR), patch.object(
        old, "R", R
    ):
        yield


def maps():
    with context():
        prev.clusters()
        prev.footprints({i: parent(i) for i in OB + list(R)})


standard = prev.inputs


def inputs(i):
    if i == 451:
        return n.w.URLS["ID-Adams"], "PARCEL_ID,PM_MAIL_NM", ("PM_MAIL_NM",), ()
    if "41001" in R[i]["id"]:
        import snowrecon_east_or as east

        return east.SOURCES["Baker"][0], "MapTaxlot", (), ()
    return standard(i)


def review(st):
    with context(), patch.object(prev, "inputs", inputs):
        clubs = old.irs(st)
        save(W / ("irs" + st), len(clubs) if clubs is not None else None)
        for i in OB + [j for j in R if j not in OB]:
            if state(i) != st:
                continue
            w = h.folder(i)
            if (w / "review").exists():
                continue
            if i not in FLOOR and read(w / "footprint")["distance_m"] > 20000 and i not in (444, 499):
                continue
            klick = "53039" in R[i]["id"]
            try:
                if klick:
                    old.klick(i, clubs)
                else:
                    prev.inspect_lots(i, clubs)
            except Exception as ex:
                print(i, type(ex).__name__, flush=True)
                save(
                    w / "review",
                    dict(lots={}, error=old.retry(old.KLICK if klick else inputs(i)[0], ex)),
                )


def fit_sets(i):
    with context(), patch.object(h, "R", R):
        w = h.folder(i)
        prev.check(i)
        groups = h.combinations(i)
        fits = {k: base.fit(p.centroid.y, p.centroid.x) for k, p in groups.items()}
        root = fits[n.key(R[i]["lots"])]
        assert old.qualified(root)
        save(w / "fits", fits)
        save(w / "fit", root)
        print(i, len(groups), len(h.eligible(i)), root["n"], root["r2"], flush=True)


def acquire(i):
    with context():
        fit_sets(i)
        if i != 478:
            if not (h.folder(i) / "dem").exists():
                prev.tnm([i])
            prev.tiles(i)


def land(i):
    with context():
        prev.layers(i)


def cluster_sets():
    config()
    pairs = read(W / "pairs")
    out = read(W / "clusters/results") if (W / "clusters/results").exists() else {}
    for pair, link in pairs.items():
        if link["gap_m"] > 0 or pair in out:
            continue
        a, b = map(int, pair.split("+"))
        ids = sorted(set(R[a]["lots"] + R[b]["lots"]))
        with context():
            url, fields, names, mail = inputs(a)
        field = fields.split(",")[0]
        geo = {}
        blocks = {}
        groups = {}
        for rec, g in nw.query(
            h.folder("clusters"), url, fields, where=field + " IN (" + ",".join(map(repr, ids)) + ")"
        ):
            j = str(rec[field]).strip()
            if j not in ids:
                continue
            geo[j] = geo[j].union(g) if j in geo else g
            token = tuple(base.norm(rec[x] or "") for x in names + mail)
            groups[j] = blocks.setdefault(token, len(blocks) + 1) if token and token[0] else None
        assert set(geo) == set(ids)
        layouts = {}
        for size in range(1, len(ids) + 1):
            for group in itertools.combinations(ids, size):
                p = sh.union_all([geo[j] for j in group]).centroid
                f = base.fit(p.y, p.x)
                layouts[n.key(group)] = dict(fit=f, connected=nw.connection(group, geo)["connected"])
        print(pair, len(layouts), sum(old.qualified(x["fit"]) for x in layouts.values()))
        out[pair] = dict(blocks=groups, layouts=layouts, source=url)
        save(W / "clusters/results", out)


def lot_maps():
    with context():
        geo = {}
        for i in FLOOR:
            fit_sets(i)
            geo.update(h.eligible(i))
        prev.footprints(geo)


def measure(i):
    with context(), patch.object(h, "R", R):
        w = h.folder(i)
        prev.check(i)
        groups = h.combinations(i)
        fits = read(w / "fits")
        assert all(base.fit(p.centroid.y, p.centroid.x) == fits[k] for k, p in groups.items())
        assert fits[n.key(R[i]["lots"])] == read(w / "fit")
        for tile in read(w / "dem")["items"]:
            proof = read(W / (Path(tile["downloadURL"]).stem + ".proof"))
            assert proof["native"] == proof["verified"]
        with patch.object(n.w, "CACHE", W / "roads" if i in (449, 483) else n.w.CACHE):
            prev.measure(i)
        assert {k: x["fit"] for k, x in read(w / "results")["layouts"].items()} == fits


def expanded(i):
    with context():
        w = h.folder(i)
        prev.check(i)
        box = sh.union_all(list(h.eligible(i).values())).envelope.buffer(0.002)
        d = nw.fetch(
            w,
            nw.TNM,
            dict(
                bbox=",".join(map(str, box.bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
        assert d["total"] == len(d["items"])
        save(w / "expanded", d)
        save(w / "dem", d)
        print(i, [x["title"] for x in d["items"]])


def overlap():
    with context():
        i = 459
        url, fields, *_ = inputs(i)
        geo = {
            str(a["OBJECTID"]) + "-" + str(a["Taxlot"]): g
            for a, g in nw.query(h.folder(i), url, fields, bounds=parent(i).bounds)
        }
        prev.footprints({j: geo[j] for j in R[i]["lots"]})


def roads():
    config()
    old.roads277()
    path = W / "roads/tl_2025_53059_roads.zip"
    if not path.exists():
        path.symlink_to(n.w.CACHE / path.name)


def boundary_sets(i, d):
    # A parcel with detached parts may share a real edge yet fail the single-polygon filter.
    geo = h.eligible(i)
    led = d["ledger"]
    graph = {
        j: {
            k
            for k in geo
            if j != k
            and led[j]["block"]
            and led[k]["block"] == led[j]["block"]
            and next(iter(nw.connection([j, k], geo)["links"].values()))["connected"]
        }
        for j in geo
    }
    extra = {
        n.key(g): sh.union_all([geo[j] for j in g])
        for g in n.ob.groups(graph, R[i]["lots"])
        if n.key(g) not in d["layouts"]
    }
    if not extra:
        return
    travel = base.travel(extra)
    for key, p in extra.items():
        assert not prev.last.prev.clear(key, d["depths"])
        fit = base.fit(p.centroid.y, p.centroid.x)
        assert old.qualified(fit)
        d["layouts"][key] = dict(
            status="boundary_review",
            fit=fit,
            getting_there_km=travel[key],
            parts=len(sh.get_parts(p)),
            depth_m=max(a["depth_m"] for j in key.split("+") for a in d["depths"][j].values()),
            rule10="unresolved",
        )


def card(i, d, pairs):
    with patch.object(prev, "R", R):
        lines = prev.card(i, d)
    if i == 451:
        lines.append(
            "Adams County · both lots match in memory. The earlier single-lot measurement covers RP18N02E310001 alone. Title and club affiliation remain unknown."
        )
    if i == 478:
        lines.append(
            "Pierce County · unknown common ownership. No native DEM. The 57 Pierce 2010 point clouds lack a same-project control. No PDAL fill."
        )
    for key, r in pairs.items():
        if "fit" in r and str(i) in key.split("+"):
            f = r["fit"]
            lines.append(
                f"Ranks {key} · shared edge {r['shared_m']} m, overlap {r['overlap_m2']} m², depth {r['depth_m']} m. Union n={f['n']} and r² {f['r2']}. None of the 15 subsets qualifies."
            )
    if i in FLOOR:
        lines.append(
            "Deed limits, conservation easements, winter road access and sale status unknown in this check."
        )
    return lines


def publish():
    config()
    pairs = read(W / "pairs")
    clusters = read(W / "clusters/results")
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    access = read(e.DOC.parent / "snowrecon_access.json")
    sites = {}
    cards = {}
    for i, x in R.items():
        uid = x["id"]
        w = h.folder(i)
        d = sites[uid] = dict(
            rank=i,
            fit=read(w / "fit"),
            footprint=read(w / "footprint"),
            getting_there_km=n.travel(access, uid),
        )
        if (w / "review").exists():
            d["review"] = read(w / "review")
        d["rule10"] = old.verdict(d["footprint"], d.get("review", {}))
        if d["footprint"]["distance_m"] <= 20000 or i in FLOOR:
            assert set(d["review"]["lots"]) == set(x["lots"])
        if i == 459:
            d["lot_footprints"] = {j: read(h.folder(j) / "footprint") for j in x["lots"]}
        if i in OB:
            d["prior"] = read(w / "prior")
        if old.qualified(d["fit"]):
            d.update(read(w / "results"))
            boundary_sets(i, d)
            d["outcome"] = d["layouts"][n.key(x["lots"])]["status"]
            for k, r in d["layouts"].items():
                if k in claims:
                    r["prior_claim"] = claims[k]
                if r["status"] != "measured":
                    r.pop("source", None)
            if i == 478:
                d["controls"] = [x["title"] for x in read(w / "control")["items"]]
                d["point_clouds"] = dict(
                    total=read(w / "lpc")["total"],
                    projects=sorted({x["title"].split()[4] for x in read(w / "lpc")["items"]}),
                )
            elif (w / "lpc").exists():
                old.bound(i, d)
        else:
            d["outcome"] = "no_R0_floor"
        cards[uid] = card(i, d, pairs)
    save(e.DOC / "rank68.json", cards)
    save(
        OUT / "sites.json",
        dict(sorted(sites.items(), key=lambda x: x[1]["rule10"].startswith("not a lead"))),
    )
    save(OUT / "adjacency.json", dict(pairs=pairs, clusters=clusters))
    runs = {w.name: nw.logs(w) for w in sorted(W.iterdir()) if (w / "log").exists()}
    # roads277 writes its census transfer under the original helper's directory.
    if "277" in runs:
        runs["roads"] = runs.pop("277")
    totals = {str(i): runs[str(i)]["bytes"] for i in FLOOR}
    totals["shared"] = sum(v["bytes"] for k, v in runs.items() if k not in totals)
    assert max(totals.values()) <= 2**31
    save(
        OUT / "sources.json",
        dict(
            checked_on="2026-12-31",
            runs=runs,
            bytes_per_run=totals,
            free=nw.guard(),
            tiles={p.stem: read(p) for p in W.glob("*.proof")},
            operating=prev.last.OLD["rule10"]["stats"],
            irs_counts={j: read(W / ("irs" + j)) for j in ("ID", "WA", "OR")},
        ),
    )


if __name__ == "__main__":
    publish()
