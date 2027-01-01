"""Recheck lane 6's preliminary cell evidence under the stricter live verdict and 3x3 test."""

from snowrecon_r153 import *
import snowrecon_honshu_sweep as hs
import snowrecon_honshu_ledger as ledger
import pyogrio.raw
from collections import Counter, defaultdict


C = hs.ROOT
M = read("scripts/snowrecon_honshu_sweep_sources.json")
FLOOR = hs.FITS[0]["floor_v2"]


def inventory():
    windows()
    d = read(T / "seeds")
    assert digest(T / "seeds") == S["seedHash"]
    rows = {}
    for pref in ("02", "03", "05"):
        n = f"N03-20260101_{pref}"
        f = ROOT / "closed" / (n + "_GML.zip")
        assert digest(f) == d["boundaries"][pref]["sha256"]
        meta, _, _, cols = pyogrio.raw.read(
            "/vsizip/" + str(f.resolve()) + "/" + n + ".shp",
            columns=["N03_004", "N03_007"],
            read_geometry=False,
        )
        names, codes = [
            cols[list(meta["fields"]).index(k)] for k in ("N03_004", "N03_007")
        ]
        for code, name in dict(zip(codes, names)).items():
            if not code or not name:
                continue
            v = d["archive"].get(code, {})
            row = rows[code] = dict(
                name=name,
                status="no archive (G空間 closed)",
                pin=v.get("sha256"),
                size=v.get("size"),
            )
            if not v:
                continue
            file = next(
                (p for p in Path("/tmp").glob("*/" + v["archive"]) if p.is_file()), None
            )
            if not file:
                continue
            if not v["size"] or not v["sha256"]:
                row.update(status="cached without both pins", bytes=file.stat().st_size)
                continue
            assert (
                file.stat().st_size == v["size"]
                and digest(file) == v["sha256"] == M["moj"][code]["sha256"]
            )
            assert digest(C / (code + ".lots")) == M["moj"][code]["lots_sha256"]
            row.update(status="verified", lotsSHA=M["moj"][code]["lots_sha256"])
    print(Counter(x["status"] for x in rows.values()), flush=True)
    dump(T / "towns", rows)


def cells153():
    if (T / "belt").exists():
        assert digest(T / "belt") == S["preliminaryCells"]
        data = read(T / "belt")
    else:
        # Recover just the measured cells and source pins, never handover parcels.
        published = read("docs/snowrecon_r153_census.json")
        data = dict(
            cells={},
            pins=published["sources"],
            codes=sorted(
                k for k, x in published["towns"].items() if x["status"] == "verified"
            ),
        )
        for k, x in published["cells"].items():
            data["cells"][k] = {
                a: x[a]
                for a in ("cm", "towns", "source", "lo", "hi", "share", "relief")
                if a in x
            }
            data["cells"][k]["stop"] = x["preliminary"]
    assert (
        hashlib.sha256(json.dumps(data["cells"], sort_keys=True).encode()).hexdigest()
        == "3bc02407860eb047bb7d2f8cdd5456fe332dec955009ab84cc4b5ec172781600"
    )
    dump(T / "sourcePins", data["pins"])
    rows = read(T / "towns")
    assert sorted(k for k, x in rows.items() if x["status"] == "verified") == sorted(
        data["codes"]
    )
    assert digest(C / "cells.json") == M["sha256"]["cells.json"]
    raw = read(C / "cells.json")
    cells = data["cells"]
    for k, v in cells.items():
        assert all(raw[t][k][0] == v["cm"] for t in v["towns"])
        v["live"] = hs.climate.verdict(v["cm"], FLOOR["threshold"], FLOOR["se"])
        if v["cm"] is not None:
            v["margin"] = v["cm"] - (FLOOR["threshold"] + FLOOR["se"])
        v["preliminary"] = v.pop("stop")
        if v["live"] != "pass":
            v["stop"] = "snow" if v["live"] else "snow unavailable"
            continue
        if not v.get("source"):
            v["stop"] = "DEM unavailable"
            continue
        v["slopeMargin"] = v["share"] - 0.30
        if v["share"] < 0.30:
            v["stop"] = "slope"
            continue
        p = hs.climate.mesh_cell(k).centroid
        ns = [
            cells.get(hs.climate.mesh_code(p.y + y / 120, p.x + x / 80), {})
            for x in (-1, 0, 1)
            for y in (-1, 0, 1)
        ]
        usable = [a for a in ns if a.get("source")]
        v["known"] = len(usable)
        v["reliefLower"] = max(a["hi"] for a in usable) - min(a["lo"] for a in usable)
        v["stop"] = (
            "qualified"
            if v["reliefLower"] >= 150
            else "relief" if len(usable) == 9 else "relief unresolved"
        )
    print(Counter(v["stop"] for v in cells.values()), flush=True)
    dump(T / "cells", cells)


def sample():
    cells = read(T / "cells")
    hs.configure()
    prev = read("docs/snowrecon_honshu_sweep.json")["towns"]
    w = windows()
    result = {}
    for code, info in read(T / "towns").items():
        if info["status"] != "verified":
            continue
        belt.guard()
        f = T / ("sample" + code)
        if f.exists():
            continue
        ids = [
            i
            for i, x in cells.items()
            if x["stop"] == "qualified" and code in x["towns"]
        ]
        if not ids:
            dump(f, {})
            continue
        labels, tree = hs.g.c.lots(code)
        oldix = {q[0] for key in ["lots", "under_size"] for q in prev[code][key]}
        meshes = np.array([hs.climate.mesh_cell(i) for i in ids])
        a, b = tree.query(meshes, predicate="intersects")
        indices = np.unique(b)
        gs = tree.geometries[indices]
        keys = [
            hashlib.sha256(z).hexdigest()
            for z in sh.to_wkb(
                sh.normalize(sh.transform(gs, lambda p: np.round(p, 6))), byte_order=1
            )
        ]
        hits = defaultdict(list)
        for u, j in zip(a, b):
            hits[j].append(u)
        lane = set(w.query(local(gs), predicate="dwithin", distance=50)[0])
        rows = {}
        for pos, (j, g, k) in enumerate(zip(indices, gs, keys)):
            z = rows[k] = dict(index=int(j))
            if j in oldix:
                z.update(stop="prior", source="docs/snowrecon_honshu_sweep.json")
                continue
            if pos in lane:
                z.update(
                    stop="lane 6",
                    source=S["publishedLane6"],
                    gap=local(g).distance(w.geometries[w.nearest(local(g))]),
                )
                continue
            cut = sh.union_all(meshes[hits[j]]).intersection(g)
            area = local(g).area
            fraction = local(cut).area / area
            z.update(area=area, fraction=fraction, margin=fraction - 0.5)
            if fraction < 0.5:
                z.update(stop="belt share")
                continue
            z.update(
                cells=[ids[t] for t in hits[j]],
                wkb=g.wkb_hex,
                fp=ledger.fingerprint(code, [labels[j]]),
            )
        print(
            code, len(rows), Counter(x.get("stop") for x in rows.values()), flush=True
        )
        dump(f, rows)
        del tree, labels


if __name__ == "__main__":
    inventory()
    cells153()
    sample()
