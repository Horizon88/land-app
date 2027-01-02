"""Replay the frozen approach window without fetching any data."""

import os, json, pickle
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy.spatial.distance import pdist
from snowrecon_r172 import data, tile, DOC, CACHE, inp
from snowrecon_r173_census import roads, local, geo, sh, m, union
from snowrecon_r173_preserve import pins, matches
from snowrecon_r151_report import travel


def archives(receipt):
    inv = receipt["inventory"]
    assert set(inv) == set(pins())
    for name, pin in pins().items():
        v = inv[name]
        assert all(v[k] == t for k, t in pin.items())
        if v["preserved"]:
            assert matches(CACHE / "moj" / name, name, pin)
    targets = json.loads(Path("scripts/snowrecon_r169_targets.json").read_bytes())
    order = sorted(
        data("r172")["rehearsal"]["expected"], key=lambda k: inv[k]["size"]
    ) + [x["url"].split("/")[-1] for x in targets]
    assert not any(inv[k]["present"] for k in order)
    return dict(**receipt, unavailable=order, requests=0, ready=False)


def build(receipt):
    scratch = Path(os.environ["SNOWRECON_SCRATCH"])
    assert scratch.name == "sr173"
    # Legacy fit imports a private file map. Supply only local tile handles.
    path = scratch / "files"
    if not path.exists():
        path.write_bytes(pickle.dumps({}))
    import snowrecon_r167_fit as f

    a = data("otaru_r142")
    d = data("r173_census")
    tree, refs, rd = roads()
    assert rd == d["roads"]
    terrain = {}

    def load(x, y, z):
        assert z == 17
        raw, h = tile(z, x, y)
        key = f"{z}/{x}/{y}"
        terrain[key] = h
        if h:
            f.files[key] = True
        return raw

    m.lidar.load = m.load = load
    gs = {k: sh.geometry.shape(x["geometry"]) for k, x in a["parcels"].items()}
    ctrl = {}
    for k, g in gs.items():
        if "trim" in d["lots"][k]:
            continue
        raw, tf, cov, _, _, inside, void = m.lidar.surface(g, masks=True)
        x = a["parcels"][k]
        if cov == 1:
            ctrl[k] = [
                float(raw[inside & ~void].min()),
                float(raw[inside & ~void].max()),
            ]
            assert ctrl[k] == [x["z_min"], x["z_max"]]
    assert ctrl
    f.b.tree = tree
    codes = {
        m.opp.snow.mesh_code(y, x)
        for g in gs.values()
        for x, y in sh.get_coordinates(g)
    }
    f.b.depths = m.opp.depths(codes, False, source="G02-12")
    assert codes == set(f.b.depths)
    rows = []
    for h, v in d["sets"].items():
        g = union(v["members"], gs, d["lots"])
        assert m.r.gid(g) == h
        z = local(g)
        r = dict(
            id="R173-" + h[:16],
            shape=h,
            members=v["members"],
            point=list(g.representative_point().coords[0]),
            area=z.area,
        )
        rows.append(r)
        if v["prior"]:
            r.update(outcome="prior record", sources=v["prior"])
            continue
        inner = z.buffer(-10)
        span = max(
            (
                pdist(sh.get_coordinates(t.convex_hull)).max()
                for t in sh.get_parts(inner)
            ),
            default=0,
        )
        r["span"] = float(span)
        if z.area < 30000:
            r.update(outcome="below 3 ha", shortfall=30000 - z.area)
            continue
        if span < 300:
            r.update(outcome="inset span", shortfall=300 - span)
            continue
        raw, tf, cov, _, _, inside, void = m.lidar.surface(g, masks=True)
        r.update(coverage=cov, void=int(void.sum()))
        r["nativeRange"] = float(np.ptp(raw[inside & ~void]))
        with patch.object(f, "shape", lambda _: z):
            lift = f.measure(0)
        r["lift"] = lift
        print(h[:8], lift["stage"], len(lift["validLines"]), flush=True)
        r.update(
            outcome=(
                "unresolved native gaps"
                if cov != 1
                else "unresolved" if lift["validLines"] else "sampled " + lift["stage"]
            )
        )
    rows.sort(
        key=lambda x: (
            0 if "lift" in x else 1 if x["outcome"] == "below 3 ha" else 2,
            x.get("lift", {}).get("margin", x.get("shortfall", 0)),
        )
    )
    travel(rows, [])
    shapes = {
        k: sh.geometry.mapping(
            geo(sh.geometry.shape(v["trim"])) if "trim" in v else gs[k]
        )
        for k, v in d["lots"].items()
    }

    return dict(
        shapes=shapes,
        archives=archives(receipt),
        controls=ctrl,
        tiles=terrain,
        snow=f.b.depths,
        rows=rows,
        cells=data("r172")["cells"],
    )


if __name__ == "__main__":
    receipt = json.loads(
        Path(os.environ["SNOWRECON_SCRATCH"], "inventory.json").read_bytes()
    )
    out = build(receipt)
    (DOC / "snowrecon_r173.json").write_text(
        json.dumps(
            inp.stamped(inp.R173, out), ensure_ascii=False, indent=2, allow_nan=False
        )
        + "\n"
    )
