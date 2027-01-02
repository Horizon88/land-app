"""Screen original outlines, retaining unknown source coverage as holds."""

from snowrecon_b71_r23_corpus import *
import snowrecon_b71_r10_land as land
from snowrecon_b71_r12_permit import measure_lots
from snowrecon_b71_r15_geometry import ledger15


def prepare(pre):
    z = read(D23 / "meta")["lots"]
    raw = pickle.loads((D23 / "raw").read_bytes())
    hs = [h for h, a in z.items() if a["k"].startswith(pre)]
    gs = np.array([raw[h] for h in hs])
    stops = defaultdict(list)
    holds = defaultdict(list)

    def screen(key, tree):
        for i in land.remove(gs, np.arange(len(gs)), tree, key):
            stops[hs[i]].append(key)

    screen("operating", land.resorts())
    if int(pre) <= 7:
        assert read(D23 / "tohoku.pin")["sha256"] == doc("b71_r10_census")["osm"]["tohoku"]["sha256"]
        with patch.object(land, "T", D23):
            for key, tree in land.osm(pre, gs):
                screen(key, tree)
    else:
        known = {}
        for k in {z[h]["k"] for h in hs}:
            if Path("docs/snowrecon_b71_r12_" + k + ".json.gz").exists():
                known.update({h: None for h in ledger15(k)["members"].values()})
        for n0 in ("b71_r10", "b71_r12"):
            d = doc(n0)
            for key in ("rows", "sites", "otherSites"):
                for row in d.get(key, []):
                    for x in row.get("land", {}).get("lots", {}).values():
                        if x["geometry"]:
                            h = ids([sh.geometry.shape(x["geometry"])])[0]
                            if x["stop"] in ("building", "piste", "lift", "winter", "operating"):
                                stops[h].append(x["stop"])
                            if not x["stop"]:
                                known[h] = None
        for h in hs:
            if h not in known:
                holds[h].append("unknown Chubu building or piste coverage")
    for n0 in ("b71_r7_ledger", "b71_r8_lots", "b71_r9_ledger"):
        d = doc(n0)
        for a in [d["cover"]] if "cover" in d else [d["axiom"]] if "axiom" in d else d.values():
            for x in a["lots"].values():
                if x["geometry"]:
                    h = ids([sh.geometry.shape(x["geometry"])])[0]
                    for key in ["building", "development", "operating"]:
                        if x["layers"].get(key, {}).get("m2", 0) > 0:
                            stops[h].append(key)
    if pre == "04":
        records = [(None, v.local(g)) for g in gs]
        for h in hs:
            holds[h].append("missing A45")
    else:
        records = measure_lots(pre, gs)
    result = {}
    parts = {}
    for h, (r, p) in zip(hs, records):
        if p.is_empty:
            stops[h].append("no permitted remainder")
        if not stops[h]:
            parts[h] = p
        result[h] = dict(land=r, stop=sorted(set(stops[h])), hold=holds[h])
    write(D23 / ("land" + pre), result)
    (D23 / ("parts" + pre)).write_bytes(pickle.dumps(parts))
    print(pre, len(hs), len(parts), sum(not holds[h] for h in parts), flush=True)


if __name__ == "__main__":
    import snowrecon_b71_r10_osm as osm

    with patch.object(osm, "T", D23):
        osm.build("tohoku", Path.home() / ".cache/snowrecon/hok-b71-r10/tohoku.osm.pbf")
    for pre in sorted({x["k"][:2] for x in read(D23 / "meta")["lots"].values()}):
        if not (D23 / ("parts" + pre)).exists():
            prepare(pre)
