"""Individual published parcel outlines only. Never infer a lot from a site hull."""

from snowrecon_b71_r22_measure import *
from snowrecon_b71_r10_land import ids
from collections import defaultdict

D23 = T / "lane23"
P23 = "docs/snowrecon_b71_r23"


def doc(n):
    return read("docs/snowrecon_" + n + ".json")


def extract():
    pins = {r["name"][:5]: r["sha256"] for r in doc("b71_r22_inventory")["pins"]}
    lots = {}
    meta = {}
    sources = defaultdict(Counter)
    excluded = defaultdict(Counter)

    def put(n, k, g, pin=None):
        if k.startswith("01") or not g:
            return
        p = sh.geometry.shape(g)
        if p.is_empty:
            return
        if k not in pins or (pin and pins[k] != pin):
            excluded[n][k] += 1
            return
        h = ids([p])[0]
        sources[n][k] += 1
        if h not in lots:
            lots[h] = p
            meta[h] = dict(k=k, pin=pins[k], sources=[])
        assert meta[h]["k"] == k
        if n not in meta[h]["sources"]:
            meta[h]["sources"].append(n)

    codes = {}
    for n in [
        "honshu_swarm_a",
        "honshu_swarm_b",
        "honshu_ledger",
        "honshu_mojgaps",
        "honshu_snowbelt",
        "honshu_edge",
    ]:
        d = doc(n)
        for a in d.get("rows", d.get("sites", [d.get("card")])) + d.get("extensions", []):
            if not (a.get("parcels") or a.get("lots") or a.get("id")):
                continue
            k = a["code"]
            if "id" in a:
                codes[a["id"]] = k
            for x in a.get("parcels", a.get("lots", [])):
                put(n, k, x["geometry"])
    for h, a in doc("honshu_cardlots")["cards"].items():
        for f in read("docs/snowrecon_honshu_cardlots/" + h + ".geojson")["features"]:
            put("honshu_cardlots", codes[h], f["geometry"], a["xml"])
    for a in doc("iwate")["sites"].values():
        for x in a["features"]:
            if x["kind"] == "lot":
                put("iwate", a["code"], x["geometry"])
    for a in doc("r154")["cards"]:
        if a["town"] == "魚沼市" and a["count"] == 1:
            put("r154", "15225", a["geometry"])
    for a in doc("b71_r6")["cards"]:
        for x in (a.get("lots") or {}).values():
            put("b71_r6", x["code"], x["geometry"])
    for n, rows in [
        ("b71_r7_ledger", [doc("b71_r7_ledger")["cover"]]),
        ("b71_r8_lots", doc("b71_r8_lots").values()),
        ("b71_r9_ledger", [doc("b71_r9_ledger")["axiom"]]),
    ]:
        for a in rows:
            for x in a["lots"].values():
                put(n, a["name"][:5], x["geometry"])
    for x in doc("b71_r8_ledger")["yuzawa"]["top"]:
        for g in x["geometry"]:
            put("b71_r8_ledger", "15461", g)
    for n in ["b71_r8", "b71_r9"]:
        for a in doc(n)["rows"]:
            for b in ("subset", "parcel"):
                for field in ("geometry", "growth"):
                    for g in (a.get(b) or {}).get(field, []):
                        put(n, a["code"], g)
    for n in ["b71_r10", "b71_r12"]:
        d = doc(n)
        for field in ["rows", "sites", "north", "otherSites"]:
            for a in d.get(field, []):
                k = a.get("k") or {"西川町": "06322", "魚沼市": "15225"}[a["name"]]
                for x in a.get("land", {}).get("lots", {}).values():
                    put(n, k, x["geometry"])
                for g in a.get("members", []):
                    put(n, k, g)
    for n in ["b71_r17", "b71_r18"]:
        for g in doc(n)["site"]["land"]["raw"]:
            put(n, "02321", g)
    print(len(lots), Counter(x["k"] for x in meta.values()), excluded, flush=True)
    return lots, dict(lots=meta, sources=sources, excluded=excluded)


if __name__ == "__main__":
    D23.mkdir(parents=True, exist_ok=True)
    lots, z = extract()
    write(D23 / "meta", z)
    (D23 / "raw").write_bytes(pickle.dumps(lots))
