"""Measure connected historical-block alternatives, preserving CD-729 and both corners and edges in the ledger."""

from native92 import *
from summit97 import ids, pid, key, base
from retry92 import retry
from rasterio.features import geometry_mask
from leaders import local
import pyogrio
from rules97 import require_hold


def run():
    refs = read(W / "summit")
    require_hold(refs)
    geo = geos()
    flags = {
        k: dict(identity="historical block only", same=ids, land="unresolved")
        for k in geo
    }
    assert all(v["same"] and v["complete"] for v in refs["lots"].values())
    assert all(read(stem(k))["ski_gap_m"] > 5 for k in geo)
    write(W / "flags", dict(checks=flags))
    native85.W = W
    with patch.object(
        native85,
        "inventory",
        lambda: (
            {"anchor": dict(lots=list(geo), rank=base["options"][key]["rank"])},
            geo,
        ),
    ), patch.object(native85, "allgeo", geos):
        native85.options()
    opts = read(W / "options")
    opts = {k: v for k, v in opts.items() if len(v["parts"]) == 1 or key in v["parts"]}
    for k, v in opts.items():
        v.pop("rank")
        v["basis"] = (
            "same recorded entity in 2024" if len(v["parts"]) > 1 else "2024 assessment"
        )
        v["candidate"] = False
    keys = [k for k, v in opts.items() if v["status"] == "qualified"]
    write(W / "options", opts)
    write(W / "chosen", keys)
    print(Counter(v["status"] for v in opts.values()), flush=True)
    journeys = [
        [
            k,
            None,
            None,
            sh.geometry.mapping(
                transform(
                    project(32612, 4326),
                    sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes()),
                )
            ),
        ]
        for k in keys
    ]
    tr = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut97", journeys)]
    )
    write(W / "travel", {k: travel(tr, k) for k in keys})
    original = n.nw.measure
    for k in keys:
        path = stem(k).with_suffix(".lidar")
        if (
            path.exists()
            and read(path).get("error") == "ValueError"
            and path.with_suffix(".paths").exists()
        ):
            path.unlink()
    src = (
        "/vsizip/"
        + str(Path(".west/close66/UT.zip").resolve())
        + "/PADUS4_0_StateUT.gdb"
    )
    _, _, wkbs, attrs = pyogrio.raw.read(
        src, layer="PADUS4_0Fee_State_UT", columns=["Mang_Name"]
    )
    tree = sh.STRtree(sh.get_parts(sh.from_wkb(wkbs[attrs[0] == "USFS"])))
    nf = local(tree, sh.union_all(list(geo.values())).envelope.buffer(25000), 32612)
    assert not nf.is_empty

    def remember(folder, ident, g, z, t, roads):
        r = original(folder, ident, g, z, t, roads)
        if r.get("missing"):
            return r
        k = "UT|" + ident
        p = sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes())
        mask = geometry_mask([p], z.shape, t, invert=True) & np.isfinite(z)
        y, x = np.unravel_index(np.argmax(np.where(mask, z, -np.inf)), z.shape)
        point = sh.Point(t * (x + 0.5, y + 0.5))
        steep = np.rad2deg(np.arctan(np.hypot(*np.gradient(z))))
        out = dict(
            routes={a: r["routes"][a] for a in ["cat", "return"]},
            high_m=float(z[y, x]),
            forest_m=p.distance(nf),
            high_to_forest_m=point.distance(nf),
            gentle_m2=int((mask & (steep < 15)).sum()),
        )
        write(stem(k).with_suffix(".paths"), out)
        return r

    with patch.object(n.nw, "measure", remember):
        measure_new()
        retry()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
