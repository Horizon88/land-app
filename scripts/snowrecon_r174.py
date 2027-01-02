"""Offline only. Run each step separately in an empty sr174 scratch."""

import os, sys, json, re, pickle, hashlib
from collections import Counter, defaultdict
from pathlib import Path
import shapely as sh, numpy as np
from snowrecon_r172 import data, DOC, CACHE, inp
from snowrecon_r160_roads import local, geo, network, m
from snowrecon_field102 import permitted_footprint
from snowrecon_r159 import hashes

T = Path(os.environ["SNOWRECON_SCRATCH"])
assert T.name == "sr174"


def save(k, x):
    (T / k).write_bytes(pickle.dumps(x))


def load(k):
    return pickle.loads((T / k).read_bytes())


def dump(k, x):
    (DOC / f"snowrecon_r174{k}.json").write_text(
        json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    )


def maps():
    from snowrecon_r167_land import maps

    save("mask", sh.box(139, 41.3, 146, 46))
    maps()


def corpus():
    r = data("r159")
    names = {k: v["name"] for k, v in r["towns"].items() if k.startswith("01")}
    pins = {h: k[:5] for k, v in r["pins"].items() if k.startswith("01") for _, h in v}
    for x in json.load(open("scripts/snowrecon_moj2026.json")):
        code = x["url"].split("/")[-1][:5]
        if code.startswith("01"):
            pins[x["sha256"]] = code
    bycode = {v: k for k, v in pins.items()}
    prov = defaultdict(set)

    def add(k, h):
        if h in pins:
            prov[k].add(h)

    for n in ["r145_census", "hok_b71_census"]:
        a = data(n)
        for k, v in a["lots"].items():
            add(k, a["towns"][v["code"]].get("sha" if n == "r145_census" else "sha256"))
    a = data("hok_b71_r4_census")
    for k, c in zip(a["ids"], a["labels"]):
        add(k, bycode.get(c))
    a = data("r167_census")
    for k, i in zip(a["ids"], a["town"][1:]):
        add(k, a["towns"][a["codes"][i]]["pin"])
    gs = {}
    seen = defaultdict(set)

    def record(v, h=None, key=None):
        if not isinstance(v, dict):
            return
        g = v.get("geometry", v)
        if not isinstance(g, dict) or g.get("type") not in ("Polygon", "MultiPolygon"):
            return
        z = sh.geometry.shape(g)
        if z.is_empty or not (139 < z.centroid.x < 146 and 41.4 < z.centroid.y < 46):
            return
        k = m.few.c.digest(z)
        seen[n].add(k)
        if k not in gs or h in pins:
            gs[k] = z
        for pin in (h, v.get("pin"), v.get("archive_sha256")):
            if isinstance(pin, str):
                add(k, pin)
        if key in prov and key != k and n != "r173":
            prov[k].update(prov[key])

    def walk(x, trail=(), pin=None):
        if isinstance(x, list):
            for v in x:
                walk(v, trail, pin)
        if not isinstance(x, dict):
            return
        if "geometry" in x and (
            any(
                t in trail
                for t in (
                    "lots",
                    "parcels",
                    "boundaries",
                    "ring",
                    "added",
                    "base",
                    "near",
                )
            )
            or "archive_sha256" in x
            or "pin" in x
        ):
            record(x, pin, trail[-1] if trail else None)
        if x.get("type") in ("Polygon", "MultiPolygon"):
            if (
                any(
                    t in trail
                    for t in (
                        "shapes",
                        "members",
                        "footprints",
                        "map_lots",
                        "parcels",
                        "shape",
                    )
                )
                and trail[-1] != "geometry"
            ):
                record(x, pin, trail[-1])
            return
        for k, v in x.items():
            if isinstance(v, (list, dict)):
                walk(v, trail + (k,), pin)

    for p in sorted(DOC.glob("snowrecon_*.json")):
        n = p.stem[10:]
        if n.startswith(("honshu", "us", "r174", "b71_r1", "b71_r2")):
            continue
        raw = p.read_bytes()
        if b'Polygon"' not in raw:
            continue
        a = json.loads(raw)
        if not isinstance(a, dict):
            continue
        ar = a.get("archives", {})
        if isinstance(ar, dict):
            for c, v in ar.items():
                if (
                    not isinstance(v, dict)
                    or not c.startswith("01")
                    or not v.get("match")
                ):
                    continue
                h = v["sha256"]
                if h not in pins:
                    continue
                for town, x in {**a.get("towns", {}), **a.get("wards", {})}.items():
                    if town == c or town == names.get(c):
                        for k in x.get("records", {}):
                            add(k, h)
        h = None
        if n in ("r149", "r150"):
            h = a["archive"]
        if n == "otaru_r142":
            h = a["archive"]["sha256"]
        if n == "hb035_tomamu":
            h = a["identity"]["sha256"]
        if n == "sapporo_verified":
            for c, v in a["wards"].items():
                if c in a["archives"] and a["archives"][c]["match"]:
                    for k in v.get("records", {}):
                        for j in a["edges"].get(k, {}):
                            add(j, a["archives"][c]["sha256"])
        if n == "yubari_ring":
            for c, v in a["archives"].items():
                for k in a["towns"][names[c]].get("adjoining", {}):
                    for j in a["towns"][names[c]]["adjoining"][k]:
                        add(j, v["sha256"])
        if n == "b71_r6":
            for card in a["cards"]:
                if card["pref"] == "01":
                    for v in card.get("lots", {}).values():
                        if card["archives"].get(v["code"]) == "verified":
                            record(v, bycode.get(v["code"]))
        if n == "r157":
            for k, adj in a["edges"].items():
                for j in adj:
                    if k in prov and len(prov[k]) == 1:
                        add(j, next(iter(prov[k])))
        if n == "r167":
            for x in a["frontier"]:
                for g, k in zip(x["shape"], x["members"]):
                    if len(prov[k]) == 1:
                        record(g, next(iter(prov[k])))
        if n == "r144":
            for x in a["regions"].values():
                walk(x, (), x["archive"])
        if n == "r173":
            continue  # derived remainders, originals in R142
        walk(a, (), h)
        print(n, len(seen[n]), flush=True)
    sources = defaultdict(list)
    for name, ks in seen.items():
        for k in ks:
            sources[k].append(name)
    keep = {k: v for k, v in gs.items() if prov[k]}
    print(
        "total",
        len(gs),
        len(keep),
        Counter(pins[sorted(prov[k])[0]] for k in keep),
        flush=True,
    )
    save(
        "corpus", (keep, {k: sorted(prov[k]) for k in keep}, dict(sources), pins, names)
    )
    save(
        "mask", sh.union_all([g.envelope.buffer(0.001).envelope for g in keep.values()])
    )


def masks():
    from snowrecon_r167_land import land, CACHE as folder
    import pyogrio.raw

    mask = load("mask")
    pins = data("hok_b71_census")["sources"]
    for tag in ["hoan", "kokuyu", "A45"]:
        src = land.D / "A45shp.zip" if tag == "A45" else folder / "A13-15_01_GML.zip"
        assert m.digest(src) == pins[src.name]["sha256"]
        if tag != "A45":
            pieces = land.load_kind(src, tag, mask, simplify=False, windowed=True)
        else:
            raw = pyogrio.raw.read(
                "/vsizip/" + str(src) + "/A45-24_01_SHP/A45-24_01_SectionofUnit.shp",
                columns=[],
                bbox=mask.bounds,
            )[2]
            windows = sh.STRtree(sh.get_parts(mask))
            pieces = []
            for g in sh.from_wkb(raw):
                for i in windows.query(g):
                    v = sh.clip_by_rect(g, *windows.geometries[i].bounds)
                    if not v.is_empty:
                        pieces.append(v if v.is_valid else v.buffer(0))
        save(tag + "174", pieces)
        print(tag, len(pieces), flush=True)


def roads():
    from snowrecon_r160 import roadkeys

    gs, *_ = load("corpus")
    keys = set()
    for g in gs.values():
        keys.update(roadkeys(local(g)))
    files = {}
    for folder in sorted(CACHE.glob("*")):
        for p in folder.glob("16-*-*"):
            k = p.name.replace("-", "/")
            if (
                k in keys
                and p.is_file()
                and p.stat().st_size
                and p.open("rb").read(1) == b"{"
            ):
                files[k] = p
    for k in keys:
        p = m.rdcl_file(k)
        if p.exists() and p.stat().st_size and p.open("rb").read(1) == b"{":
            files.setdefault(k, p)
    pins = {k: m.digest(p) for k, p in files.items()}
    tree, refs = network(files, files)
    print("road tiles", len(keys), len(files), len(refs))
    save("roads", (tree, refs, pins))


def overlay():
    import snowrecon_r167_land as land

    gs, proven, src, pins, names = load("corpus")
    ids = sorted(gs)
    codes = {k: pins[proven[k][0]] for k in ids}
    arr = np.array([gs[k] for k in ids])
    mask = load("mask")
    sh.prepare(mask)
    assert sh.covers(mask, arr).all()

    def valid(g):
        v = local(g)
        if isinstance(v, sh.geometry.base.BaseGeometry) and not v.is_valid:
            return sh.union_all([q for q in sh.get_parts(sh.make_valid(v)) if q.area])
        return v

    land.local = valid
    save("pool", (ids, codes, arr, range(len(ids)), None))
    land.load = lambda k: load(k + "174" if k in ("A45", "hoan", "kokuyu") else k)
    land.overlay()
    ok, evidence = load("eligible")
    for k, v in evidence.items():
        if names[codes[k]] in {town for _, town in m.few.b.japan.LISTED}:
            v["stops"]["道有林 hold"] = names[codes[k]]
            ok.pop(k, None)
    save("eligible", (ok, evidence))
    print("eligible", len(ok))
    land.graph()


if __name__ == "__main__":
    globals()[sys.argv[1]]()
