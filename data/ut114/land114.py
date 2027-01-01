from first114 import *
from supplement101 import urls
from check113 import lookup
import summit108
from collections import Counter


def document(i):
    u = "https://www.arcgis.com/sharing/rest/content/items/" + i + "/data"
    try:
        a = fetch(u, params=dict(f="json")).json()
        txt = json.dumps(a).lower()
        return dict(
            url=u,
            available=bool(a and "error" not in a),
            pair_ids=[k for k in read(W / "wasatch114") if k in txt],
            terms=[
                t
                for t in [
                    "ski resort",
                    "mayflower",
                    "deer valley",
                    "soldier hollow",
                    "permit boundary",
                    "jordanelle",
                ]
                if t in txt
            ],
        )
    except Exception as e:
        return dict(url=u, error=error(e))


def runs(zone):
    p = transform(s.project(32612, 4326), zone.buffer(25000)).envelope
    out = []
    for line in (summit108.CACHE.parent / "honshu-retry/runs.geojson").open("rb"):
        if not line.startswith(b'{"geometry"') or b"[-111." not in line:
            continue
        a = json.loads(line.rstrip(b",\n\r"))
        if a["properties"].get("status") != "operating":
            continue
        g = sh.force_2d(sh.geometry.shape(a["geometry"]))
        if p.intersects(g):
            z = transform(s.project(4326, 32612), sh.make_valid(g))
            if z.distance(zone) <= 25000:
                out.append(z)
    return sh.union_all(out)


def run():
    lots = {k: sh.from_wkb(g) for k, g in read(W / "wasatch114").items()}
    p = sh.union_all(list(lots.values()))
    cat = read(D / "catalog.json")
    with ThreadPoolExecutor(4) as pool:
        docs = list(pool.map(document, cat[2]["items"][:2] + cat[3]["items"][:1]))
    write(D / "plans.json", docs)
    lines = runs(p)
    rec = dict(nearest_m=p.distance(lines), length_m=lines.length)
    u, cols = urls["Wasatch"]
    rec["source"] = u
    hits = set()
    try:
        oid = fetch(u, params=dict(f="json")).json()["objectIdField"]
        groups = {}
        for g in sh.get_parts(lines):
            groups.setdefault(
                tuple(int(x // 5000) for x in g.centroid.coords[0]), []
            ).append(g)
        for gs in groups.values():
            region = sh.union_all(gs)
            for a, g in shapes(u, region.buffer(1), oid):
                if g.intersection(region).length > 0:
                    hits.add(a[oid])
    except Exception as e:
        rec["coverage_error"] = error(e)
    rec["run_parcels"] = len(hits)
    with ThreadPoolExecutor(3) as pool:
        candidates = list(pool.map(lookup, sorted(lots)))
    rec["candidate_status"] = dict(Counter(v for v, t in candidates))
    rec["comparable"] = sum(bool(t) for v, t in candidates)
    rec["matches"] = 0
    if rec["comparable"]:
        from blocks113 import token

        for key in hits:
            row = one(u, oid, str(key), cols)
            if row:
                _, t = token(row)
                if t and any(t == other for _, other in candidates):
                    rec["matches"] += 1
    rec["result"] = "match" if rec["matches"] else "unresolved"
    write(D / "operations.json", rec)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
