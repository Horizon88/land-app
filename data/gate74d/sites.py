"""Revisit reported blocks before scheduling new terrain. No ownership downloads."""

from control import WORK, OUT, pinned, DOSSIER, gate
from grid import read, save, load, dump, sh, transform, inv, project, D, W, Path
from mask70 import fits, alaska
from measure import roads, nw, rasterio, np
from lidar import targets
import subprocess
import snowrecon_us72 as cache669
from snowrecon_owner_blocks import edges
from collections import Counter

OLD = Path("data/snowrecon_us_mask70")
PRE = Path(".west/mask70")
DOC = Path("docs/snowrecon_us")


def dossier(name):
    import json

    return json.loads(
        subprocess.check_output(
            ["git", "show", DOSSIER + ":data/ut72/" + name + ".json"]
        )
    )


def assemble():
    aff = dossier("affiliation")["lots"]
    near = dossier("contacts")["Cache"]
    adj = {k: set() for k in aff}
    roots = {"16-021-0001", "16-021-0002"}
    for k in roots:
        adj[k].update(roots - {k})
    for row in near:
        if not row["private"]:
            continue
        for k, v in row["contacts"].items():
            if v["connected"]:
                adj[k].add(row["parcel"])
                adj[row["parcel"]].add(k)
    combos = gate.same_owner(adj, {k: r["block"] for k, r in aff.items()}, roots)
    assert tuple(sorted(roots)) in combos
    return combos


def measured():
    options = assemble()
    review = dossier("review")
    flags = read(D / "flags.json")["counties"]
    geo = load(W / "blocks.gz")
    ring = load(D / "neighbours.json.gz")
    old = read(D / "cards.json")
    ledger = {
        r["county"] + "|" + r["parcel"]: r
        for r in load(D / "ledger.json.gz")
        if r["reason"] == "candidate"
    }
    items = {**review["pairs"], **review["follow"]}
    singles = {k: i for i, k in targets()}
    extra = {
        k: i for i, k in enumerate(sorted(k for k in review["follow"] if "+" in k), 101)
    }
    result = {}
    for k, v in items.items():
        c, pids = k.split("|")
        ids = pids.split("+")
        p = sh.union_all([sh.geometry.shape(geo[c + "|" + s]) for s in ids])
        g = sh.make_valid(transform(inv, p))
        fit = gate.site_fit(g)
        before = old[k] if k in review["pairs"] else v
        if k in review["pairs"]:
            folder = W / str(104 if c == "Davis" else 115)
        else:
            i = extra[k] if k in extra else singles[k]
            folder = Path(".west/ut72") / ("state19" if i == 19 else str(i))
        lots = []
        for s in ids:
            key = c + "|" + s
            if key in ledger:
                b = ledger[key]
            else:
                b = next(
                    r[s]["sources"]
                    for a, r in ring.items()
                    if a.startswith(c + "|")
                    and s in r
                    and r[s]["reason"] == "connected"
                )
            checks = {}
            for name in ["pad", "sma", "state"]:
                m = b[name]
                assert m.get("uncovered_m2", 0) < 0.1 and (
                    not m["area_m2"] or m["strip"]
                )
                checks[name] = dict(
                    width_m=m.get("width_m", 0), depth_m=m.get("depth_m", 0)
                )
            lots.append(checks)
        land = gate.land_status(
            inside=v["rule10"] == "reject",
            subdivision=any(flags[c]["lots"][s]["plat_match"] for s in ids),
        )
        row = dict(
            fit=fit,
            lots=lots,
            land=land,
            getting_there_km=before["getting_there_km"],
            basis="same_owner" if c == "Cache" else "ownership_unverified",
            native_missing=before["grid"]["missing"],
        )
        result[k] = row
        if row["native_missing"]:
            row["result"] = gate.decision(
                {},
                fit,
                native_verified=False,
                lots=lots,
                cat_clear=False,
                descent_clear=False,
                land=land,
            )
            continue
        meta = before["grid"]
        if "source" in meta:
            controls = dossier("calibration")
            assert len(controls) == 2 and all(r["accepted"] for r in controls.values())
        else:
            assert all(r["identical"] for r in meta["windows"])
        x, _, _, y = meta["bounds"]
        z = np.load(folder / "block.npy", mmap_mode="r")
        t = nw.measure(
            folder, k, g, z, rasterio.transform.from_origin(x, y, 1, 1), roads(p)
        )
        assert not t["missing"] and t["fit"]["floor_m"] == fit["floor_m"]
        assert t["return_m"] == before["terrain"]["return_m"]
        # The 1 m replay uses the existing route graph. The snow term in descent
        # orders tops, never restricts return bottoms or clips the lot.
        gates = t["gates"]
        data = dict(
            drop=t["relief_m"],
            road_m=t["road_m"],
            steep_sustained=not gates["steep"]["pass"],
            return_15_25_m=t["return_m"],
            transport=bool(t["routes"]["cat"]["line"]),
            vert_above_floor_m=gates["floor"]["value"],
            ski_ac_above_floor=gates["floor"]["ski_ac"],
            models={gate.us.CFG["active"]: dict(days_without_refill=t["days"])},
        )
        assert gate.us.evaluate(data)["gates"] == gates
        safe = {s: t["routes"][s]["clear"] for s in ["cat", "return", "tracked"]}
        result0 = gate.decision(
            data,
            fit,
            native_verified=True,
            lots=lots,
            land=land,
            cat_clear=safe["cat"],
            descent_clear=safe["return"],
        )
        misses = {s for s, h in gates.items() if not h["pass"]}
        warning = "steep" in misses and safe["cat"] and safe["return"]
        if warning:
            misses.remove("steep")
        discretion = misses == {"intermediate"} and 0 < 150 - t["return_m"] <= 5
        row.update(
            result=result0,
            steep_review=warning,
            discretion_review=discretion,
            inputs=data,
            gates=gates,
            safe=safe,
            source=meta.get("source", "USGS native 1 m"),
            steep_pct=t["steep_pct"],
            longest_m=t["steep_max_run_m"],
            exposure=t["exposure"],
        )
        print(k, result0, t["return_m"], flush=True)
    save(OUT / "reported.json", dict(cache_groups=options, rows=result))


if __name__ == "__main__":
    pinned()
    measured()
