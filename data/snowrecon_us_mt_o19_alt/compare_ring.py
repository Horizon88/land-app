"""Compare the new private lot in all connected subsets of the selected ring."""

from ring import (
    WORK,
    shapes,
    read,
    t,
    sh,
    alt,
    private,
    high,
    ids,
    six,
    D,
    PIN,
    nw,
    n,
    e,
    np,
    a,
    transform,
)
from itertools import combinations
from pathlib import Path


def groups(g):
    selected = sorted(
        i for i, r in alt["ledger"].items() if r["block"] == "selected" and i != private
    )
    for size in range(5):
        for group in combinations(selected, size):
            parts = sorted([private, *group])
            if nw.connection(parts, g)["connected"]:
                yield "+".join(parts)


def main():
    raw = shapes()
    pad = read(WORK / "check/pad")
    public = sh.union_all(
        [sh.geometry.shape(v["geometry"]) for v in pad + read(WORK / "check/state")]
    )
    geo = {i: g.difference(public) for i, g in raw.items()}
    meta = read(WORK / "block.info")
    z = np.load(WORK / "block.npy", mmap_mode="r")
    x, _, _, y = meta["bounds"]
    grid = a.Affine(1, 0, x, 0, -1, y)
    assert meta["epsg"] == 32612
    floor = alt["comparison"]["fit"]["floor_m"]
    proj = n.w.projector(raw[high].centroid.x)[0]

    def peak(g):
        p = transform(proj, g)
        mask = a.geometry_mask([p], z.shape, grid, invert=True)
        values = z[mask]
        assert values.size and np.isfinite(values).all()
        return float(values.max())

    peaks = {
        i: peak(p)
        for i, p in geo.items()
        if not p.is_empty and alt["ledger"][i]["block"] == "selected"
    }
    flags = read(WORK / "check/checks")
    lots = {}
    for i in six:
        p = raw[i]
        f = flags["lots"][i]
        public_lot = i != private
        assert (
            f["acres"] > 0
            and (read(WORK / "ring")[i]["kind"] == "Exempt Property") == public_lot
        )
        forest_m2 = {}
        for r in pad:
            if r["forest"]:
                area = transform(
                    proj, p.intersection(sh.geometry.shape(r["geometry"]))
                ).area
                if area:
                    forest_m2[r["unit"]] = forest_m2.get(r["unit"], 0) + area
        if public_lot:
            assert sum(forest_m2.values()) > transform(proj, p).area * 0.95
        summit = peak(p)
        lots[i] = dict(
            contacts=alt["ledger"][i]["contacts"],
            block=alt["ledger"][i]["block"],
            type=read(WORK / "ring")[i]["kind"],
            forest_overlap_m2=forest_m2,
            manager=(
                "USFS (federal fee)" if public_lot else "private block, manager unknown"
            ),
            peak_m=summit,
            ceiling_m=summit - floor,
            private_peak_m=peaks.get(i),
            private_ceiling_m=None if public_lot else peaks[i] - floor,
            rule10={k: v for k, v in f.items() if k != "outcome"},
            reason=(
                "Excluded as exempt federal forest. Shared public identity is not proof of club ownership."
                if public_lot
                else "Same recorded block. Compare clipped terrain only. PAD-US width exceeds 5 m. Affiliation unresolved."
            ),
        )
    assert alt["recorded_block"]["status"] == "same_owner"
    assert flags["lots"][private]["outcome"] == "unresolved"
    assert alt["boundary"][private]["sources"]["pad"]["width_m"] > 5
    result = dict(
        pin=PIN,
        reference={
            k: flags[k]
            for k in (
                "source",
                "osm",
                "polygons",
                "eligible_parcels",
                "reference_entities",
                "reference_pairs",
                "empty_records",
                "missing_mail",
            )
        },
        recorded_block=alt["recorded_block"],
        date=t.DAY,
        grid=meta,
        floor_m=floor,
        ledger=alt["ledger"],
        lots=lots,
        boundary={i: alt["boundary"][i] for i in (high, private)},
        layouts={},
    )
    t.save(WORK / "peaks", result)
    roads = n.roads(sh.union_all(list(raw.values())), raw[high].centroid.x)
    jobs = []
    for k in groups(raw):
        parts = k.split("+")
        g = sh.union_all([geo[i] for i in parts])
        ceiling = max(peaks[i] for i in parts) - floor
        row = dict(ceiling_m=ceiling, status="boundary_review", promote=False)
        result["layouts"][k] = row
        if k in alt["extensions"]:
            r = alt["extensions"][k]
            row["source"] = "pinned alternate.json"
        elif len(parts) > 3:
            row["reason"] = (
                "Excluded from larger assemblies. New lot exceeds the 5 m PAD-US limit. Direct four-lot extension already measured for comparison."
            )
            continue
        elif ceiling < 145:
            row["reason"] = "Below 145 m ceiling"
            continue
        else:
            nw.check_prior([k])
            path = WORK / (k + ".result")
            if not path.exists():
                left, bottom, right, top = transform(proj, g).buffer(55).bounds
                j = max(0, 3 * int((left - x) // 3))
                i = max(0, 3 * int((y - top) // 3))
                cropped = z[
                    i : 3 * int(np.ceil((y - bottom) / 3)),
                    j : 3 * int(np.ceil((right - x) / 3)),
                ]
                r = nw.measure(
                    WORK, k, g, cropped, grid * a.Affine.translation(j, i), roads
                )
                t.save(path, r)
            r = read(path)
            row["source"] = "USGS 1 m"
        assert not r["missing"]
        print(k, r["return_m"], r.get("days"), flush=True)
        jobs.append(
            (k, None, None, sh.geometry.mapping(sh.union_all([raw[i] for i in parts])))
        )
        row.update(
            {
                name: r[name]
                for name in [
                    "fit",
                    "return_m",
                    "vertical_m",
                    "days",
                    "gates",
                    "road_m",
                    "steep_pct",
                    "steep_max_run_m",
                    "shortfall",
                ]
            }
        )
        row["clear"] = {name: v["clear"] for name, v in r["routes"].items()}
        row["exposure_m2"] = r["exposure"].get("avalanche_exposure", {}).get("area_m2")
        row["terrain"] = r.get("terrain_assessment", r.get("assessment"))
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    for k, *_ in jobs:
        result["layouts"][k]["travel"] = n.travel(data, k)
    t.save(D / "ring.json", result)


if __name__ == "__main__":
    main()
