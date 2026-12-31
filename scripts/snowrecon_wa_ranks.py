"""Washington follow-up. Cadastral comparison values never leave memory."""

import time, os, json
from pathlib import Path
import snowrecon_rank_nw as nw
from snowrecon_rank_nw import e, n, read, save, sh, transform

W = Path(os.getenv("WA53_WORK", "/tmp/wa53"))
OUT = e.D / "snowrecon_us_wa_ranks"
S = nw.WA
STATE = read(e.DOC / "owner-blocks/west/sources.json")["WA"]["url"]
OLD = read(nw.OUT / "sites.json")[S]
PARENTS = {
    r["snowrecon_id"]: r
    for r in read(e.DOC / "pnw-sweep/index.json")["rows"]
    if r["snowrecon_id"] in [S, "PNW-53041-034760000000", "PNW-53041-034792000000"]
}


def retry():
    w = nw.folder(S)
    for delay in [0, 2, 5]:
        time.sleep(delay)
        d = nw.fetch(w, nw.SNO, {"f": "json"})

        if d.get("layers"):
            raise RuntimeError("County recovered. Recheck comparison fields.")
        assert d.get("status") == "error"
    fields = nw.fetch(w, STATE, {"f": "json"})["fields"]
    assert not any("owner" in x["name"].lower() for x in fields)


def floor_first(uid):
    w = nw.folder(uid)
    row = PARENTS[uid]
    g = sh.geometry.shape(row["geometry"])
    fit = nw.snow(g)
    print(uid, fit, flush=True)
    assert fit["floor_m"] == row["floor_m"]
    save(w / "floor", fit)
    return fit["floor_m"] is not None


def evaluate(uid):
    w = W / uid
    root = PARENTS[uid]["parcel"]
    geo = nw.geometry(w)
    public = sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(w / "pad")])
    graph = {k: {v for v in geo if k != v and nw.connection([k, v], geo)["connected"]} for k in geo}
    groups = {
        n.key(g): sh.union_all([geo[i].difference(public) for i in g])
        for g in n.ob.groups(graph, [root])
    }
    prior = OLD["layouts"] if uid == S else {}
    nw.check_prior(set(groups) - set(prior))
    fits = {k: nw.snow(g) for k, g in groups.items() if k not in prior}
    save(w / "fits", fits)
    z, t, meta = checked_grid(w, geo, read(w / "floor"), fits)
    _, info = nw.private(w, geo, z, t)
    save(w / "info", info)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [
            (
                "audit",
                [[k, None, None, sh.geometry.mapping(g)] for k, g in groups.items() if k not in prior],
            )
        ],
    )
    rows = dict(prior)
    for k in sorted(groups, key=lambda k: (k.count("+"), k)):
        if k in prior:
            continue
        file = w / (k + ".row")
        if not file.exists():
            nw.guard()
            r = nw.measure(w, k, groups[k], z, t, roads)
            assert r["fit"] == fits[k]
            r["getting_there_km"] = n.travel(access, k)
            save(file, r)
        rows[k] = read(file)
        print(k, rows[k]["status"], rows[k].get("return_m"), rows[k].get("assessment"), flush=True)
    save(w / "result", dict(grid=meta, details=info, layouts=rows))


def valid(f):
    return f["floor_m"] is not None and f["n"] >= 6 and f["r2"] >= 0.4


def select(uid):
    w = W / uid
    d = read(w / "dem")
    if uid == S:
        d["items"] = [x for x in d["items"] if "Western_North_2016" in x["downloadURL"]]
        assert len(d["items"]) == 1
        save(w / "dem", d)
    return d["items"]


LEWIS = "https://maps.lewiscountywa.gov/"


def ledger(uid):
    w = W / uid
    root = PARENTS[uid]["parcel"]
    near = {k: sh.geometry.shape(p) for k, p in read(w / "near").items()}
    fwd = n.w.projector(near[root].centroid.x)[0]
    contacts = {}
    for k, p in near.items():
        if k == root:
            continue
        b = nw.contact(transform(fwd, near[root]), transform(fwd, p))
        kind = "overlap" if b["overlap_m2"] else "edge" if b["shared_m"] else "corner"
        assert (k in nw.geometry(w)) == b["connected"]
        contacts[k] = dict(
            boundary=b,
            type=kind,
            block=None,
            classification="unknown",
            reason="ownership_unverified" if b["connected"] else "corner only",
        )
    return dict(
        root=root,
        ownership="unverified",
        contacts=contacts,
        geometry_source=STATE,
        county=nw.SNO if uid == S else LEWIS,
        reason=(
            "County returned error on three attempts (0, 2, 5 seconds). "
            if uid == S
            else "County publishes parcels_NoOwner.zip. Parcel search redirects to a disclaimer. "
        )
        + "State layer has no ownership field.",
    )


def summary(uid):
    w = W / uid
    data = read(w / "result")
    led = ledger(uid)
    root = led["root"]
    prior = nw.prior(uid)
    prior["contacts"] = (
        "done · docs/snowrecon_us/owner-blocks/west/wa/ledger.json.gz · WA-"
        + PARENTS[uid]["county"]
        + "-"
        + root
    )
    if uid == S:
        for k in ["parent_lidar", "steep", "exposure", "forest_corner", "exact_margins"]:
            prior[k] = "done for parent · #472 data/snowrecon_us_rank_nw/sites.json · " + root
    screen = next(
        json.loads(line.strip().rstrip(","))
        for line in (e.DOC / "land-screen.js").read_text().splitlines()
        if line.strip().startswith('["' + uid + '"')
    )
    for key, row in data["layouts"].items():
        if key == root:
            continue
        row.update(
            ownership="ownership_unverified",
            boundary_review=any(data["details"][k]["depth_m"] > 5 for k in key.split("+")),
        )
    best = nw.choose(data["layouts"], root, data["details"])
    return dict(
        data,
        before=prior,
        ledger=led,
        best=best,
        rule10=screen[1],
        built_on=screen[2],
        floor_check=read(w / "floor"),
        outcome=(
            "pending_lidar"
            if any(r["missing"] for r in data["layouts"].values())
            else "no_better_layout" if best == root else "comparison_only"
        ),
    )


def lines(s):
    root = s["ledger"]["root"]
    r = s["layouts"][root]
    n_add = len(s["layouts"]) - 1
    edges = sum(v["boundary"]["connected"] for v in s["ledger"]["contacts"].values())
    out = nw.lines(s)
    out[1] = (
        f"{len(s['ledger']['contacts'])} adjoining lots · {edges} edge neighbours · {n_add} geometric extensions. Ownership unverified. No new lead."
    )
    out.insert(2, s["ledger"]["reason"])
    if r["missing"]:
        out[0] = "USGS 1 m · Incomplete coverage"
        out.insert(3, f"All {n_add+1} layouts pending lidar. No return or capacity inferred.")
    else:
        assert {v["return_m"] for v in s["layouts"].values()} == {139.5}
        out.insert(
            3,
            "All 15 extensions still return 139.5 m, 10.5 m short. Outside discretion. Parent from #472.",
        )
        for k, d in s["details"].items():
            if d["public_m2"]:
                out.append(
                    f"{k} · public overlap removed · {d['public_m2']} m², depth {d['depth_m']} m."
                    + (" Boundary review." if d["depth_m"] > 5 else "")
                )
    return out


def publish():
    sites = {u: summary(u) for u in PARENTS}
    handoff = {}
    for uid, s in sites.items():
        root = s["ledger"]["root"]
        for k, r in s["layouts"].items():
            if k != root:
                handoff[k] = dict(
                    parent=uid,
                    added=sorted(set(k.split("+")) - {root}),
                    status=r["status"],
                    ownership=r["ownership"],
                    boundary_review=r["boundary_review"],
                    getting_there_km=r["getting_there_km"],
                    follow_up="Comparison only. Verify affiliation, improvements, assessed value, title, easements, winter access and sale status before any lead.",
                )
    runs = {u: nw.logs(W / u) for u in sites}
    runs["discovery"] = nw.logs(W)
    tiles = {p.stem + ".tif": read(p) for p in W.glob("*.proof")}
    same = sites[S]["grid"]["windows"][0]["tile"]
    assert tiles[same]["native"] == read(nw.OUT / "sources.json")["tiles"][same]["native"]
    save(OUT / "sites.json", sites)
    save(OUT / "handoff.json", handoff)
    save(
        OUT / "sources.json",
        dict(
            runs=runs,
            tiles=tiles,
            claims_checked=nw.check_prior(
                [k for s in sites.values() for k in s["layouts"] if k not in OLD["layouts"]]
            ),
            finish_free=nw.guard(),
        ),
    )
    save(e.DOC / "wa-ranks.json", {k: lines(v) for k, v in sites.items()})


def checked_grid(w, geo, parent, fits):
    if not valid(parent) or not all(map(valid, fits.values())):
        raise RuntimeError("no_R0_floor")
    nw.guard()
    return nw.grid(w, geo)


def prepare(uid, row):
    w = nw.folder(uid)
    g = sh.geometry.shape(row["geometry"])
    key = row["parcel"]
    geo = {
        r["ORIG_PARCEL_ID"]: p
        for r, p in nw.query(w, STATE, "ORIG_PARCEL_ID", bounds=g.buffer(0.0002).bounds)
    }
    area = geo[key]
    near = {k: p for k, p in geo.items() if p.intersects(area)}
    assert all(nw.re.fullmatch("[0-9]{10,18}", k or "") for k in near)
    save(w / "near", {k: sh.geometry.mapping(p) for k, p in near.items()})
    save(
        w / "geo",
        {
            k: sh.geometry.mapping(p)
            for k, p in near.items()
            if k == key or nw.connection([key, k], near)["connected"]
        },
    )
    nw.survey(uid)

    # No Montana state layer for Washington.
    from unittest.mock import patch

    save(w / "state", [])
    with patch.object(nw, "WA", uid):
        nw.land(uid)


def run():
    from unittest.mock import patch

    W.mkdir(exist_ok=True, parents=True)
    if any(W.iterdir()):
        raise RuntimeError("Use a fresh WA53_WORK directory")
    with patch.object(nw, "W", W):
        for uid in PARENTS:
            if not floor_first(uid):
                raise RuntimeError("no_R0_floor")
        retry()
        for uid, row in PARENTS.items():
            prepare(uid, row)
        for uid in sorted(PARENTS, reverse=True):
            for item in select(uid):
                # Share the eastern seam tiles with rank 31.
                nw.tile(uid, item)
            evaluate(uid)
        publish()


if __name__ == "__main__":
    run()
