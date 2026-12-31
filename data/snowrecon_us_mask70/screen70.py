"""Offline spatial join of in-mask parcels to earlier work and public edges."""

from acquire70 import B, MASK, area, W, D, read, save, sh, project, transform
from collections import defaultdict, Counter
from pathlib import Path
import gzip, json, pyogrio
from mask70 import fits, qualifies
from snowrecon_nv_r0_newcells import previous
from snowrecon_owner_blocks import overlap

U = Path("docs/snowrecon_us")


def prior(state):
    refs = defaultdict(set)
    if state == "NV":
        refs, _ = previous()
        refs["8090013"].add("R2-NV-8090013")
        for k, v in read(U / "nv-sweep/report.json")["also_in"].items():
            refs[k].update(v)
        for c in read(U / "nv-sweep/r0-newcells/report.json")["cells"]:
            for a in c["parcels"]:
                refs[a["apn"]].add("nv-sweep/r0-newcells/" + str(c["cell"]))
        for c in json.load(gzip.open(U / "fs-edge/nv.ledger.json.gz")):
            for a in c["parcels"]:
                if a["county"] in ("Elko", "Humboldt"):
                    refs[a["pid"]].add("fs-edge/" + str(c["fit"]["cell"]))
        for c in json.load(gzip.open(U / "owner-blocks/west/nv/ledger.json.gz"))[
            "clusters"
        ]:
            for k in c["lots"]:
                refs[k].add("owner-blocks/" + c["key"])
    else:
        for k in read("data/snowrecon_ak_blocks/kenai/report.json")["lots"]:
            refs[k].add("ak_blocks/kenai")
        for a in read("data/snowrecon_ak_kenai/evidence.json"):
            for k in a["parcel"].split("+"):
                refs[k.strip()].add("ak_kenai/evidence")
    for keys, r in read("data/snowrecon_us_lidar_claims.json").items():
        for k in keys.split("+"):
            refs[k].add("claims/" + r["id"])
    return refs


def records(n):
    for f in sorted((W / n).glob("[0-9]*")):
        for a, g in read(f):
            yield a, sh.geometry.shape(g)


def land(state):
    if state == "NV":
        z = Path.home() / ".cache/snowrecon/us/truckee/NV.zip"
        meta, _, wkb, cols = pyogrio.raw.read(
            f"/vsizip/{z}/PADUS4_0_StateNV.gdb",
            layer="PADUS4_0Fee_State_NV",
            columns=["Own_Type", "Mang_Name"],
        )
        d = dict(zip(meta["fields"], cols))
        for g, o, m in zip(sh.from_wkb(wkb), d["Own_Type"], d["Mang_Name"]):
            if o != "PVT":
                yield m, g
    else:
        xy = project(4326, 3338)
        for a, g in records("sma"):
            m = a["ADMIN_AGENCY_CODE"]
            if m not in ("PVT", "UND"):
                yield m, transform(xy, g)


def cut(tree, p):
    return sh.union_all(
        [
            sh.make_valid(tree.geometries[i]).intersection(p)
            for i in tree.query(p, predicate="intersects")
        ]
    )


def screen(state):
    refs = prior(state)
    xy = project(4326, 5070 if state == "NV" else 3338)
    landrows = list(land(state))
    public = sh.STRtree([g for _, g in landrows])
    edge = sh.STRtree([g for m, g in landrows if m in ("BLM", "USFS")])
    rows = []
    for n in (B if state == "AK" else [k for k in MASK if k != "Southcentral"]):
        groups = defaultdict(list)
        for a, g in records(n):
            groups[a.get("APN", a.get("PARCEL_ID"))].append((a, g))
        for k, parts in sorted(groups.items(), key=lambda v: str(v[0])):
            g = sh.union_all([p for a, p in parts])
            p = transform(xy, g)
            r = dict(range=n, parcel=k, area_m2=p.area)
            rows.append(r)
            if not k:
                r.update(reason="missing ID")
            elif refs[k]:
                r.update(reason="prior", citations=sorted(refs[k]))
            elif state == "AK" and any(
                a.get("OWN_TYPE_1") != "Private" for a, _ in parts
            ):
                r.update(reason="not private")
            elif not area(n).covers(g):
                r.update(
                    reason="mask edge",
                    outside_m2=transform(xy, g.difference(area(n))).area,
                )
            else:
                r["edge_m"] = p.distance(edge.geometries[edge.nearest(p)])
                if r["edge_m"] > 5:
                    r.update(reason="no contact")
                else:
                    c = cut(public, p)
                    o = overlap(p, c)
                    if o:
                        r["overlap"] = {
                            k: v for k, v in o.items() if not k.startswith("bounds")
                        }
                    if o and o["status"] != "strip":
                        r.update(reason="public overlap")
                    else:
                        f = fits(state, g.centroid.x, g.centroid.y)
                        r.update(
                            fit=f, reason="candidate" if qualifies(f) else "own R0"
                        )
        print(n, Counter(r["reason"] for r in rows if r["range"] == n), flush=True)
    save(W / (state + "-ledger.json"), rows)


if __name__ == "__main__":
    for state in ["AK", "NV"]:
        screen(state)
