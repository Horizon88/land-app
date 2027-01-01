"""Apply pinned M1 to the actual return and connected private terrain."""

from snowrecon_ravalli113 import (
    D,
    R,
    W,
    read,
    save,
    keys,
    labels,
    polys,
    sh,
    xy,
    inv,
    transform,
    edge,
    m,
    gate,
    patch,
    queue,
)
from snowrecon_mtroutes111 import rt, loop, sweep, np
from scipy.sparse.csgraph import connected_components


def decision(row, fit, layers, native, cat, down, start):
    result = gate.decision(
        row,
        fit,
        native_verified=native,
        lots=layers,
        cat_clear=cat,
        descent_clear=down,
        land="unresolved",
    )
    if start < fit["floor_m"]:
        return "start_below_floor"
    if not cat or not down:
        return "route_unresolved"
    return result


def run():
    records = {}
    native = read(D / "basin/native.json")[0]
    verified = native["info"]["sha256"] == read(R / "basin/native.json")[0]["info"][
        "sha256"
    ] and all(
        x["different"] == 0 and x["valid"] and x["resolution_m"] == 1
        for x in native["tests"]
    )
    easement = sh.union_all(
        [sh.geometry.shape(x["geometry"]) for x in read(R / "extended.json")]
    )
    for i, data in read(D / "basin/fits.json").items():
        v = read(D / f"stop-{i}.json")
        v["status"] = "return_under_150" if not v["qualifying"] else v["status"]
        save(D / f"stop-{i}.json", v)
        names = data["lots"]
        lots = [k for k in keys if labels[k] in names]
        assert len(names) == len(lots) <= 5 and all(
            read(R / "flags.json")[k]["block"] == "Q6" for k in lots
        )
        p = sh.union_all([polys[k] for k in lots])
        job = m.f.n.row(i, transform(edge.ll, p))
        with patch.multiple(m, D=D, W=W):
            raw, t, _, q, _ = m.window("basin", i, job)
        z, t = loop.smaller(raw, t)
        mask = sweep.geometry_mask([q], z.shape, t, invert=True)
        angle = sweep.base_angle(z)
        a, d, L, g = rt.links(z, mask, q, t)
        ok = abs(g) <= 25
        graph = rt.csr_matrix((L[ok], (a[ok], d[ok])), shape=(z.size, z.size))
        _, cc = connected_components(graph, directed=False)
        pick = v["longest"]
        foot = np.ravel_multi_index(loop.rowcol(t, *xy(*pick["bottom"])), z.shape)
        reach = mask & (cc.reshape(z.shape) == cc[foot])
        fit = data["fit"]

        def above(mask):
            return gate.us.above_floor((z, mask, angle, 9), fit)

        ground = above(reach)
        by_lot = {}
        for k in lots:
            local = sweep.geometry_mask(
                [transform(xy, transform(edge.ll, polys[k]))], z.shape, t, invert=True
            )
            by_lot[labels[k]] = dict(
                above(local & reach),
                gentle_pct=float(100 * (angle[local] < 15).mean()),
                highest_m=float(z[local].max()),
            )
        models = gate.us.capacity(
            ground["ski_ac_above_floor"], ground["vert_above_floor_m"]
        )
        terr = v["terrain"]
        assert models["private_tracked"]["days_without_refill"] == terr["days"]
        row = dict(
            **ground,
            road_m=pick["road_m"],
            steep_sustained=terr["sustained_m"] >= rt.terrain.SUSTAINED_M,
            return_15_25_m=pick["drop_m"],
            transport=terr["peak_reachable"],
            models=models,
            drop=terr["relief_m"],
        )
        track = read(D / f"route-{i}.json")
        overlaps = {}
        uses = {}
        for mode, path in track["paths"].items():
            line = sh.LineString(path["polyline"])
            overlaps[mode] = transform(xy, easement.intersection(line)).length
            uses[mode] = [
                labels[k]
                for k in lots
                if transform(edge.xy, line).intersection(polys[k]).length > 0
            ]
        layers = [read(R / "basin/upper-boundary.json")[k]["sources"] for k in lots]
        label = decision(
            row,
            fit,
            layers,
            verified,
            track["clear"] and not overlaps["cat"],
            track["clear"] and not overlaps["descent"],
            pick["start_m"],
        )
        result = gate.us.evaluate(row)
        print(i, label, by_lot, overlaps, uses, flush=True)
        records[i] = dict(
            lots=names,
            by_lot=by_lot,
            uses=uses,
            overlap_m=overlaps,
            site_easement_m2=p.intersection(transform(edge.xy, easement)).area,
            label=label,
            gates=result["gates"],
            margin_m=pick["drop_m"] - 150,
            start_margin_m=pick["start_m"] - fit["floor_m"],
            floor_m=fit["floor_m"],
            terrain=terr,
            exposure_m2=track["exposure"]["area_m2"],
        )
    govern(records)


def govern(records):
    """Keep the pre-addition floor when a changed fit leaves both tracks untouched."""
    anchor = read(D / "stop-0.json")
    for i, row in records.items():
        stop = read(D / f"stop-{i}.json")
        assert row["uses"] == dict(cat=anchor["lots"], descent=anchor["lots"])
        assert read(D / f"route-{i}.json")["paths"] == read(D / "route-0.json")["paths"]
        floor = anchor["fit"]["floor_m"]
        margin = stop["longest"]["start_m"] - floor
        assert margin < 0
        row.update(label="start_below_floor", floor_m=floor, start_margin_m=margin)
        stop.update(
            status=row["label"],
            route_floor_m=floor,
            route_start_margin_m=margin,
            fit_only=stop["fit"] != anchor["fit"],
        )
        if stop["fit_only"]:
            row["sensitivity"] = dict(
                floor_m=stop["fit"]["floor_m"],
                start_margin_m=stop["longest"]["start_m"] - stop["fit"]["floor_m"],
                scope="fit_only",
                **{k: row.pop(k) for k in ("by_lot", "gates", "terrain")},
            )
        save(D / f"stop-{i}.json", stop)
    save(D / "evaluation.json", records)


if __name__ == "__main__":
    run()
