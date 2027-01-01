"""Check distinct site shapes and preserve the exact measured base for every route."""

from snowrecon_b71_r18_results import *
import snowrecon_b71_r13_flow as flow
from snowrecon_b71_r18_route import mapped_routes, context18
from snowrecon_b71_r18_network import numbers
import snowrecon_b71_r13_land as zoning


def select(stage):
    data = read(B / ("results" + stage))
    rows = data["results"]
    groups = defaultdict(list)
    for h, x in rows.items():
        if x["verdict"] == "survey pass":
            groups[x["k"]].append(h)
    for k, ids0 in groups.items():
        roots = [h for h in ids0 if h in data["roots"]] or ids0
        choices = [
            min(
                ids0 if stage != "original" else roots,
                key=lambda h: (len(rows[h]["group"]), rows[h]["distance"], h),
            ),
            min(roots, key=lambda h: (-rows[h]["median"], rows[h]["distance"], h)),
            min(roots, key=lambda h: (rows[h]["distance"], h)),
        ]
        yield k, list(dict.fromkeys(choices)), ids0


def dossiers(stage, k, picks, variants):
    root = B / (stage + k)
    root.mkdir(exist_ok=True)
    rows = read(B / ("results" + stage))["results"]
    allq = read(B / "original") if stage == "original" else {q["shape"]: q for q in read(B / "jobs")}
    extra = read(B / ("results" + stage))["subsets"]["subs"]
    allq.update(extra)
    gs, tree, ix, suffix, local = surroundings(k)
    lookup = ledger15(k)["members"]
    if k == "15225":
        local = pickle.loads((B / "chubu/local").read_bytes())
    hashes = ids(gs)
    focus = {h: [lookup[str(i)] for i in rows[h]["group"]] for h in variants}
    out = {}
    check = []
    short = []
    needed = set()
    for h, hs in focus.items():
        q = allq[h]
        r = rows[h]
        raw = gs[[ix[a] for a in hs]]
        shape = sh.union_all(raw)
        m = v.local(shape)
        gaps = {hashes[i]: m.distance(v.local(gs[i])) for i in tree.query(v.geo(m.buffer(5.1).envelope))}
        near = {key: dist for key, dist in gaps.items() if dist <= 5 and key not in hs}
        needed.update(hs)
        needed.update(near)
        out[h] = dict(lots=hs, neighbours=near)
        check.append(dict(id=h, members=list(map(mapping, raw))))
        if h not in picks:
            continue
        d = read(B / (("sub" if h in extra else "trial" if stage == "original" else "new") + h))
        road = next(t for t in r["roads"] if t["index"] == r["best"])
        short.append(
            dict(
                id=h,
                members=[mapping(geom15(k, q))],
                trial=d["votes"][r["best"]],
                point=road["base"],
                lift=r["lift"],
                road=road,
                keys=q["keys"],
            )
        )
    network = B / "chubu/network" if k == "15225" else T / ("network" + suffix)
    link = root / "network"
    if link.is_symlink() and link.resolve() != network.resolve():
        link.unlink()
    if not link.exists():
        link.symlink_to(network)
    zone = sh.union_all(gs[[ix[a] for a in needed]])
    with patch.object(v, "T", root), patch.object(v, "load", lambda _: local), patch.object(
        v, "resorts", lambda: north15.previous.nearby(zone)
    ):
        context18(check, local, north15.previous.nearby(zone), root)
        write(root / "short", short)
        if k == "15225":
            mapped_routes(root)
        else:
            v.routes5()
    for h, r in read(root / "context").items():
        out[h]["mapped"] = r
    for a in read(root / "routed"):
        h = a["id"]
        gate = a["route"]["gate"]
        for s in gate.get("segments", []):
            s["source"] = "Tohoku OSM" if suffix else "Chubu OSM"
        out[h].update(
            route=gate,
            descent=a["trial"]["reference"],
            permitted=a["members"],
            travel={
                key: dict(
                    place=n,
                    km=dist,
                    mapped=a["route"][key].get("metres"),
                    gaps=a["route"][key].get("connectors"),
                    reason=a["route"][key].get("reason"),
                )
                for key, (n, dist) in a["travel"].items()
            },
        )
        if "line" not in gate:
            continue
        crosses = {}
        for name, line in [
            ("base gap", [a["point"], gate["line"][0]]),
            ("mapped", gate["line"]),
            ("road gap", [gate["line"][-1], gate["target"]]),
        ]:
            geo = sh.LineString(line)
            hits = tree.query(geo, predicate="intersects")
            ll = v.local(geo)
            cut = {hashes[i]: ll.intersection(v.local(gs[i])).length for i in hits}
            needed.update(cut)
            crosses[name] = dict(
                lots=cut, unplaced=ll.difference(sh.union_all(v.local(gs[hits]))).length
            )
        out[h]["crossed"] = crosses
    hs = sorted(needed)
    raw = gs[[ix[a] for a in hs]]
    records = [dict(k=k, geometry=mapping(t), warnings={}) for t in raw]
    pins = report10.warnings(records)
    park = report10.PRESERVED / "p1" / f"A10-15_{k[:2]}_GML.zip"
    parks = None
    if (
        park.exists()
        and hashfile(park) in Path("scripts/snowrecon_honshu_snowbelt_sources.json").read_text()
    ):
        pins[park.name] = hashfile(park)
        parks = sh.union_all(
            [v.local(t) for t in report10.r.vector(park, sh.box(*sh.total_bounds(raw)).buffer(0.001))]
        )
    lots = {}
    for h, p, r, (rec, cut) in zip(hs, raw, records, measure_lots(k, raw)):
        a = r["warnings"]
        a["A10"] = v.local(p).intersection(parks).area if parks is not None else None
        for src in ("protection", "national", "A45"):
            a[src] = rec["clips"].get(src, {}).get("area_m2", 0)
        if k in ("06322", "15225"):
            folder = CACHE / ("hok-b71-r13" if k == "06322" else "hok-b71-r12") / "public"
            if not (root / "public").exists():
                (root / "public").symlink_to(folder)
            with patch.object(zoning, "K", k), patch.object(zoning, "T", root), patch.object(
                zoning,
                "read",
                lambda _: [
                    t for t in read(folder / "log.json") if t["name"].startswith(("A09-", "A29-"))
                ],
            ):
                for row in zoning.city(p):
                    pins[row["name"]] = row["sha256"]
                    a["urban planning" if row["name"].startswith("A09") else "urban use"] = row["m2"]
        lots[h] = dict(rec, areas=a, strip=bool(cut.buffer(-10).is_empty))
    file = base.verified(census()["towns"][k]["file"])
    assert hashfile(file) == ledger()["archives"][k]
    pins[file.name] = hashfile(file)
    write(root / "parcels", dict(picks=picks, lots=lots, variants=out, pins=pins))
    finish(root, k)


def finish(root, k):
    data = read(root / "parcels")
    lots = data["lots"]
    labels = B / ("labels" + k)
    if not labels.exists():
        numbers(k)
    table = read(labels)
    for h in lots:
        lots[h]["lot"] = table[h]
    assert all(t.get("lot") for t in lots.values())
    write(root / "land", data)
    print(k, len(lots), flush=True)


def hazard(stage, k):
    root = B / (stage + k)

    def additional(keys):
        batch = [u for u in keys if not locate18(u).exists() and u not in used("17")]
        acquire(batch[: 800 - len(used("17"))], "17")

    for x in read(root / "routed"):
        if "line" not in x["route"]["gate"]:
            continue
        with patch.object(flow, "T", root), patch.object(flow, "path", locate18), patch.object(
            flow, "acquire13", additional
        ):
            flow.audit(x)


def crossings(k, site, root):
    # Screen whole parcels crossed by a connector separately from the survey land.
    keys = sorted(
        {i for h in site["picks"] for c in site["variants"][h]["crossed"].values() for i in c["lots"]}
    )
    gs, _, ix, _, local = surroundings(k)
    if k == "15225":
        local = pickle.loads((B / "chubu/local").read_bytes())
    raw = gs[[ix[i] for i in keys]]
    group = [dict(id=i, members=[mapping(p)]) for i, p in zip(keys, raw)]
    context18(group, local, north15.previous.nearby(sh.union_all(raw)), root, "crossings")
    return read(root / "crossings")


if __name__ == "__main__":
    setup18()
    stage = sys.argv[1]
    for k, picks, variants in select(stage):
        file = B / (stage + k) / "land"
        if not file.exists() or set(read(file)["variants"]) != set(variants):
            dossiers(stage, k, picks, variants)
        if "flow" in sys.argv:
            hazard(stage, k)
