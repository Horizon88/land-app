"""Follow-up to #702. Keep the original inventory order and replay evidence."""

from pathlib import Path
import sys
import snowrecon_queue111a as a
from snowrecon_queue111a import read, save, load, np, rio, sh

W = Path("/tmp/sra112")
D = Path("data/snowrecon_us_mtfinish")
DOC = Path("docs/snowrecon_us/mtfinish")
groups = [a.Q[i][0] for i in range(121, 166)] + [
    k for k in a.E if k.startswith("131871")
]


def prepare():
    a.geom(groups)
    a.layers(groups)


def oregon():
    for i, j in [(10, 20), (20, 22)]:
        a.oregon(i, j)


def source(i):
    k, ms = a.Q[i]
    m = ms[0]
    d = load(m["source"])
    if i >= 153:
        return d["layouts"][k], d["grid"]
    if i in [123, 132, 137]:
        win = {123: "43159405101010000", 132: "43159405101010000", 137: k}[i]
        return (
            {},
            load("data/snowrecon_us_neighbour_evidence/windows.json")["windows"][win],
        )
    if 133 <= i <= 136:
        return (
            {},
            load("data/snowrecon_us_broadwater5/window-check.json")["windows"][
                "comparison_window"
            ],
        )
    v = d["layouts"][m["path"].split("/")[2]]
    return v, v["grid"] if i == 121 else d["grids"][v["grid"]]["info"]


def acquire(start=121, end=165):
    for i in range(start, end + 1):
        info = source(i)[1]
        file = W / (str(info.get("sha256") or i) + ".npy")
        if file.exists() or i in [123, 132, 133, 134, 135, 136, 137]:
            continue
        print(i, info["bounds"], flush=True)
        z, t = a.grid(info)
        print(i, a.digest(z), info.get("sha256"), flush=True)
        np.save(file, z)


def survey(prefix="131"):
    import snowrecon_easement_wa as ce
    import snowrecon_sale_title as title
    from snowrecon_mt96_extension import r

    if prefix == "131" and not (W / "blocks").exists():
        a.check_block()
    ids = sorted({i for k in groups if k.startswith(prefix) for i in k.split("+")})
    lots = {k: a.shape(k) for k in ids}
    area = sh.union_all(list(lots.values())).envelope.buffer(0.0001)
    params = dict(
        geometry=",".join(map(str, area.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
        returnZ="false",
        returnM="false",
        f="geojson",
        geometryPrecision=9,
    )
    url = (
        "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"
    )

    def query(url, fields, where="1=1"):
        d = a.request(url + "/query", dict(params, outFields=fields, where=where))
        assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
            "exceededTransferLimit"
        )
        return [
            (sh.make_valid(sh.geometry.shape(t["geometry"])), t["properties"])
            for t in d["features"]
            if t.get("geometry")
        ]

    near = query(url, "PARCELID")
    out = {}
    maps = list(r.idaho.maps())
    from snowrecon_mt59_screen import identity, fields
    from snowrecon_mt96_extension import c

    keys = sorted(
        {v["PARCELID"] for q, v in near if any(p.intersects(q) for p in lots.values())}
    )
    attrs = a.request(
        url + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, keys)) + ")",
            outFields=fields + ",Subdivision,PropType,TotalBuildingValue,TotalValue",
            returnGeometry="false",
            f="json",
        ),
    )
    assert not attrs.get("exceededTransferLimit")
    rec = {t["attributes"]["PARCELID"]: t["attributes"] for t in attrs["features"]}
    assert set(keys) == set(rec)
    pairs = {i: identity(v) for i, v in rec.items()}
    blocks = {
        i: (
            prefix + "-" + str(keys.index(min(j for j in keys if pairs[j] == v)) + 1)
            if all(v)
            else None
        )
        for i, v in pairs.items()
    }
    projected = {
        k: c.geometry(dict(geometry=sh.geometry.mapping(p))) for k, p in lots.items()
    }
    _, _, raw, _ = a.edge.pyogrio.raw.read(
        f"/vsizip/{a.edge.mt.CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Easement_State_MT",
        columns=[],
        bbox=sh.union_all(list(projected.values())).bounds,
    )
    easements = sh.union_all(sh.make_valid(sh.from_wkb(raw)))

    if prefix == "131":
        assert a.same_block(ids, read(W / "blocks")["blocks"]) and a.same_block(
            ids, blocks
        )
    for k, p in lots.items():
        assert any(p.equals(q) for q, v in near if v["PARCELID"] == k)
        proj = a.nw.n.w.projector(p.centroid.x)[0]
        adj = []
        for q, v in near:
            if v["PARCELID"] == k or not p.intersects(q):
                continue
            contact = a.transform(proj, p.intersection(q))
            adj.append(
                dict(
                    id=v["PARCELID"],
                    length_m=contact.length,
                    area_m2=contact.area,
                    block=blocks[v["PARCELID"]],
                    same_block=a.same_block([k, v["PARCELID"]], blocks),
                )
            )
        v = rec[k]
        out[k] = dict(
            block=blocks[k],
            contacts=adj,
            operating_intersections=sum(
                int(projected[k].intersects(q)) for _, q in maps if q.area
            ),
            checks=dict(pad_easement_m2=projected[k].intersection(easements).area),
            built=v["PropType"] == "Improved Property"
            or (v["TotalBuildingValue"] or 0) > 0,
            high_value=(v["TotalValue"] or 0) >= 1000000
            or (v["TotalBuildingValue"] or 0) >= 500000,
            subdivision=bool(v["Subdivision"]),
        )
    for name, (src, _, where) in zip(
        ["nced", "state", "acquisitions", "sales", "forest_exchange"],
        [(ce.NCED, None, "1=1"), (ce.STATE, None, "1=1"), *title.EXCHANGES],
    ):
        try:
            features = query(src, "", where)
            for k, p in lots.items():
                out[k]["checks"][name] = sum(
                    int(p.intersection(q).area > 0) for q, _ in features
                )
        except Exception as exc:
            print(name, type(exc).__name__, flush=True)
            for k in ids:
                out[k]["checks"][name] = "unresolved " + type(exc).__name__
        save(W / ("survey" + prefix), out)


def composite():
    d = load("data/snowrecon_us_rank_mt63/chain.json")
    info = d["grid"]
    x, _, _, y = info["bounds"]

    def section(sub):
        l, b, r, h = sub["bounds"]
        return np.s_[y - h : y - b, l - x : r - x]

    z, _ = a.grid(info)
    assert a.digest(z) == d["identity"]["extended_sha256"]
    survey, ref = d["survey_grid"], d["reference_grid"]
    u, _ = a.grid(survey)
    v, _ = a.grid(ref)
    assert a.digest(u) == survey["sha256"] and a.digest(v) == ref["sha256"]
    out = dict(
        components=[a.digest(g) for g in [z, u, v]],
        target=info["sha256"],
        expected_changes=d["identity"]["different"],
    )
    for label in (
        "reference_only",
        "survey_then_reference",
        "zero_exterior_diagnostic",
    ):
        g = z.copy()
        if label == "zero_exterior_diagnostic":
            g.fill(0)
        if label != "reference_only":
            g[section(survey)] = u
        before = int(np.count_nonzero(g[section(ref)] != v))
        g[section(ref)] = v
        out[label] = dict(
            changed=before, sha256=a.digest(g), matches=a.digest(g) == info["sha256"]
        )
        print(label, out[label], flush=True)
        np.save(W / label, g)
    save(W / "composite", out)


def old(i, k, g):
    if i in [123, 132, 137]:
        data = load("data/snowrecon_us_neighbour_evidence/layouts.json")[k]["fits"]
        names = next(iter(data.values()))["windows"]
        a.nw.n.WORK = folder = W / ("hist" + str(i))
        folder.mkdir(exist_ok=True)
        for name in names:
            info = load("data/snowrecon_us_neighbour_evidence/windows.json")["windows"][
                name
            ]
            if not (folder / (name + ".npy")).exists():
                z, t = a.grid(info, 3)
                np.save(folder / (name + ".npy"), z)
                save(folder / (name + ".info"), info)
        (z, t), used = a.nw.n.window(a.nw.n.row(k, g))
        return z, t, used
    info = source(i)[1]
    original = info["bounds"][2]
    extended = dict(
        info,
        bounds=[*info["bounds"][:2], original + 1500, info["bounds"][3]],
        windows=[],
    )
    for rec in info["windows"]:
        x, y, w, h = rec["window"]
        extended["windows"].append(
            dict(rec, window=[x, y, w + 1500 if x + w < 10012 else w, h])
        )
    file = W / "wide.npy"
    if not file.exists():
        z, t = a.grid(extended, 3)
        prev, _ = a.grid(info, 3)
        z[:, : prev.shape[1]] = prev
        np.save(file, z)
    return (
        np.load(file),
        rio.Affine(3, 0, info["bounds"][0], 0, -3, info["bounds"][3]),
        ["comparison_window + eastern extension"],
    )


def replay():
    for start, end in [(121, 137), (138, 152), (153, 165)]:
        replay_batch(start, end)


def replay_batch(start, end):
    for i in range(start, end + 1):
        dest = W / str(i)
        if dest.exists():
            continue
        k, ms = a.Q[i]
        if not all((W / "layer" / j).exists() for j in k.split("+")):
            continue
        g = a.retained(k)
        fit = a.gate.site_fit(g)
        epsg, p, _ = a.rt.project(a.nw.n.row(k, g))
        v, info = source(i)
        assert epsg == info["epsg"]
        historical = i in [123, 132, 133, 134, 135, 136, 137]
        if historical:
            z, t, used = old(i, k, g)
            sig = a.digest(z)
        else:
            used = [info["sha256"]]
            z = np.load(W / (used[0] + ".npy"), mmap_mode="r")
            sig = a.digest(z)
            assert sig == used[0]
            x, _, _, Y = info["bounds"]
            l, b, r, h = p.buffer(60).bounds
            row = max(0, int((Y - h) // 3) * 3)
            col = max(0, int((l - x) // 3) * 3)
            z = z[
                row : int(np.ceil((Y - b) / 3)) * 3, col : int(np.ceil((r - x) / 3)) * 3
            ]
            t = rio.Affine(1, 0, x + col, 0, -1, Y - row)
        assert sh.box(*rio.transform.array_bounds(*z.shape, t)).covers(p.buffer(5))
        mask = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        assert np.isfinite(z[mask]).all()
        if not historical:
            z, t = a.route_grid(z, t, epsg)
        roads = a.segments(a.nw.n.roads(g, g.centroid.x))
        s = a.stops(
            z.astype(float),
            t,
            p,
            roads,
            fit["floor_m"] if fit["floor_m"] is not None else np.inf,
        )
        print(
            i,
            s["longest"]["drop_m"],
            ms[0]["return_m"],
            s["within"],
            s["vertical_m"],
            fit["status"],
            flush=True,
        )
        save(
            dest,
            dict(
                stops=s,
                fit=fit,
                sha256=sig,
                inputs=used,
                required=int(mask.sum()),
                route_transform=list(t),
                shape=list(z.shape),
            ),
        )


def diagnose():
    composite()
    data = read(W / "composite")
    old = data["zero_exterior_diagnostic"]
    assert old["matches"] and old["changed"] == data["expected_changes"]
    rows = read(a.D / "ranks.json")[:7]
    a.geom([r["id"] for r in rows])
    info = a.ref(91)[1]
    x, y, X, Y = info["bounds"]
    t = rio.Affine(1, 0, x, 0, -1, Y)
    z = np.load(W / "survey_then_reference.npy", mmap_mode="r")
    zero = np.load(W / "zero_exterior_diagnostic.npy", mmap_mode="r")
    assert a.digest(z) == rows[0]["sha256"]
    bad = zero == 0
    assert (z[bad] > 0).all() and np.array_equal(z[~bad], zero[~bad])
    data["zero_cells"] = int(bad.sum())
    data["layouts"] = []
    checks = read(a.D / "boundaries.json")
    for r in rows:
        k = r["id"]
        assert all(
            max(v["width_m"], v["depth_m"]) <= 5
            for j in k.split("+")
            for v in checks[j].values()
        )
        g = a.shape(k)
        _, p, _ = a.rt.project(a.nw.n.row(k, g))
        mask = a.geometry_mask([p], z.shape, t, invert=True)
        data["layouts"].append(
            dict(
                rank=r["rank"],
                id=k,
                affected_cells=int(bad[mask].sum()),
                prior_relief_m=r["prior"]["relief_m"],
                corrected_relief_m=r["stops"]["relief_m"],
                return_m=r["stops"]["longest"]["drop_m"],
                vertical_m=r["stops"]["vertical_m"],
            )
        )
    save(W / "diagnosis", data)


def travel():
    geos = {k: a.retained(k) for k in groups}
    access = a.nw.n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, sh.geometry.mapping(g)] for k, g in geos.items()])],
    )
    save(W / "travel", {k: a.nw.n.travel(access, k) for k in geos})


def hood():
    from snowrecon_nv_mt_lidar_floor import identity

    rows = list(load("data/snowrecon_us_warners96/layouts.json").values())[10:]
    (tile,) = rows[0]["usgs"]["tiles"]
    assert all(v["usgs"]["tiles"] == [tile] for v in rows)
    path = W / "hood.tif"
    if not path.exists():
        blob, size = a.request(tile["url"], span=(0, tile["bytes"] - 1))
        assert size == tile["bytes"]
        path.write_bytes(blob)
    result = identity(path)
    result["shape"] = list(result["shape"])
    assert result == tile["native"]
    save(W / "hood", result)


def resort():
    from unittest.mock import patch
    import snowrecon_audit82 as audit
    import snowrecon_dd_west as west

    classes = {}

    def post(state, **params):
        data = a.request(audit.idaho.MT + "/query", params)
        for f in data["features"]:
            v = f["properties"]
            classes[v["PARCELID"]] = west.classify(
                audit.idaho.identity("MT", v)[0] or ""
            )
        return data

    ids = sorted({j for k in groups for j in k.split("+")})
    with patch.object(audit, "W", W), patch.object(audit.a, "post", post), patch.object(
        audit.idaho, "get", lambda url: a.request(url, raw=True)
    ):
        audit.resort(ids, "rule10")
    assert set(read(W / "rule10")) == set(ids)
    save(W / "types", {k: classes[k] for k in ids})


def compare():
    """Retain the original above-floor route when a longer line starts below R0."""
    rows = {}
    for i in range(122, 133):
        d = read(W / str(i))
        k = a.Q[i][0]
        g = a.retained(k)
        epsg, p, _ = a.rt.project(a.nw.n.row(k, g))
        if i in (123, 132):
            z, t, _ = old(i, k, g)
        else:
            x, y, X, Y = source(i)[1]["bounds"]
            t = rio.Affine(*d["route_transform"][:6])
            row, col = int(Y - t.f), int(t.c - x)
            h, w = d["shape"]
            native = np.load(W / (d["sha256"] + ".npy"), mmap_mode="r")[
                row : row + 3 * h, col : col + 3 * w
            ]
            z, t = a.route_grid(native, rio.Affine(1, 0, t.c, 0, -1, t.f), epsg)
        s = d["stops"]
        best = s["best"].copy()
        start = float(z.flat[best["start_cell"]])
        assert start - z.flat[best["stop_cell"]] == best["drop_m"]
        floor = d["fit"]["floor_m"]
        if start < floor:
            assert i == 129
            parent = read(W / "122")
            assert set(a.Q[122][0].split("+")) <= set(k.split("+"))
            # Re-index the preserved parent on this union and check both endpoint elevations.
            base = rio.Affine(*parent["route_transform"][:6])
            best = parent["stops"]["best"].copy()
            for field in ("start_cell", "stop_cell"):
                x, y = a.rt.coords(
                    base, np.array([best[field]]), tuple(parent["shape"])
                )[0]
                assert p.covers(sh.Point(x, y))
                c, r = ~t * (x, y)
                best[field] = int(r) * z.shape[1] + int(c)
            assert (
                z.flat[best["start_cell"]] - z.flat[best["stop_cell"]] == best["drop_m"]
            )
        assert z.flat[best["start_cell"]] >= floor
        rows[str(i)] = dict(
            unrestricted_top_m=start,
            retained=dict(
                **best,
                top_m=float(z.flat[best["start_cell"]]),
                bottom_m=float(z.flat[best["stop_cell"]]),
            ),
        )
        save(W / "compare", rows)


PREFIXES = ("131", "43", "471696", "471698", "353", "471505")


def land():
    for prefix in PREFIXES:
        survey(prefix)
    resort()


def prior(i):
    k, ms = a.Q[i]
    m = ms[0]
    v = load(m["source"])
    for field in m["path"].strip("/").split("/"):
        v = v[int(field)] if isinstance(v, list) else v[field]
    parent = source(i)[0]
    exposure = v.get("exposure", parent.get("exposure", {})) or {}
    exposure = exposure.get("avalanche_exposure", exposure)
    if i == 121 or i >= 153:
        cat, down = [v["routes"][x]["clear"] for x in ("cat", "return")]
    elif i in (123, 132):
        cat, down = v["cat"], v["descent"]
    else:
        cat, down = v["cat_clear"], v.get("return_clear", v.get("return_line_clear"))
    return dict(
        cat=cat,
        descent=down,
        steep_pct=v.get("pct_35p", v.get("steep_pct")),
        longest_steep_m=v.get("steep_max_run_m", v.get("run_m")),
        exposure_m2=exposure.get("area_m2"),
    )


def publish():
    parcels = {}
    rule = read(W / "rule10")
    for flags in rule.values():
        flags["resort_match_exact"] = flags.pop("operator_match_exact")
    types = read(W / "types")
    for prefix in PREFIXES:
        for k, v in read(W / ("survey" + prefix)).items():
            assert rule[k]["land"] == "unresolved"
            v.update(
                rule10=rule[k],
                recorded_class=types[k],
                boundary=read(W / "layer" / k)["checks"],
            )
            parcels[k] = v
    assert all(len(x["checks"]) == 6 for x in parcels.values())
    save(D / "parcels.json", parcels)
    travel = read(W / "travel")
    blocks = {k: v["block"] for k, v in parcels.items()}

    def checks(k):
        ids = k.split("+")
        near = {c["id"] for j in ids for c in parcels[j]["contacts"]} - set(ids)
        matching = {
            c["id"]
            for j in ids
            for c in parcels[j]["contacts"]
            if c["same_block"] and c["length_m"] > 0
        } - set(ids)
        return dict(
            travel=travel[k],
            connected=a.continuous(ids),
            same_block=a.same_block(ids, blocks),
            neighbours=sorted(near),
            matched_edges=sorted(matching),
            built=[j for j in ids if parcels[j]["built"]],
            high_value=[j for j in ids if parcels[j]["high_value"]],
            recorded_class=types[ids[0]],
            nearest_ski_m=min(rule[j]["gap_m"] for j in ids),
            rule10="unresolved",
            rights="unresolved",
            winter="unresolved",
            sale="unknown",
            deed="unknown",
        )

    cards = read(a.DOC / "summary.json")["cards"]
    for c in cards:
        k = c["id"]
        c.update(checks(k))
        assert all(
            not any(
                parcels[j][v]
                for v in (
                    "built",
                    "high_value",
                    "subdivision",
                    "operating_intersections",
                )
            )
            for j in k.split("+")
        )
        assert c["connected"] and c["same_block"]
        assert a.retained(k).buffer(1e-8).covers(sh.LineString(a.archived(k)))
        assert all(not any(parcels[j]["checks"].values()) for j in k.split("+"))
    rows = read(a.D / "ranks.json")[30:]
    paired = read(W / "compare")
    for row in rows:
        i = row["rank"]
        k = row["id"]
        assert a.Q[i][0] == k
        r = read(W / str(i))
        s = r["stops"]
        assert s["longest"]["drop_m"] >= row["prior"]["return_m"]
        row.update(r, **checks(k), earlier=prior(i), paired=paired.get(str(i)))
        assert row["same_block"]
        if s["within"] == 0:
            status = "no stop meets both thresholds"
        elif s["vertical_m"] < 150:
            status = "vertical shortfall"
        elif row["prior"]["days"] < 3:
            status = "capacity shortfall"
        else:
            assert (
                row["connected"] and row["earlier"]["cat"] and row["earlier"]["descent"]
            )
            assert row["paired"]["retained"]["drop_m"] == row["prior"]["return_m"]
            status = "existing route · access unresolved"
        row.update(
            status=status,
            vertical_margin_m=s["vertical_m"] - 150,
            return_margin_m=s["longest"]["drop_m"] - 150,
        )
    retries = read(a.D / "oregon.json")[10:]
    for i, row in enumerate(retries, 11):
        k = row["id"]
        proof = read(W / "or" / k)
        orig = load("data/snowrecon_us_warners96/layouts.json")[k]
        assert not proof["additional"] and not row["controls_pass"]
        if not proof["error"]:
            assert proof["products"] == [orig["usgs"]["tiles"][0]["url"]]
        row.update(
            proof,
            number=i,
            status="pending lidar",
            native_missing=orig["usgs"]["missing"],
            native_required=orig["usgs"]["required"],
        )
    summary = dict(
        cards=cards,
        ranks=rows,
        oregon=retries,
        diagnosis=read(W / "diagnosis"),
        native_oregon=read(W / "hood"),
        counts={
            x: sum(r["stops"][x] for r in rows)
            for x in ("endpoints", "qualifying", "within", "above_within")
        },
    )
    save(DOC / "summary.json", summary)
    logs = a.records()
    total = sum(t["bytes"] for t in logs)
    assert total <= 2**30
    save(
        D / "run.json",
        dict(
            controls=read(W / "controls"),
            total_bytes=total,
            minimum_free_bytes=min(t["before"] for t in logs),
            by_host={
                host: sum(t["bytes"] for t in logs if t["host"] == host)
                for host in sorted(set(t["host"] for t in logs))
            },
        ),
    )


if __name__ == "__main__":
    a.W = W
    W.mkdir(exist_ok=True)
    ops = [
        prepare,
        oregon,
        hood,
        land,
        acquire,
        replay,
        compare,
        diagnose,
        travel,
        a.controls,
        publish,
    ]
    for op in sys.argv[1:]:
        {fn.__name__: fn for fn in ops}[op]()
