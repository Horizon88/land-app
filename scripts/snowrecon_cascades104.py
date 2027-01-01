"""Within-county high-corner holdings. An unverified singleton is never a group."""

from snowrecon_remainder104 import (
    Counter,
    D,
    ThreadPoolExecutor,
    W,
    a,
    c,
    edge,
    query,
    read,
    save,
    sh,
    stage,
    sys,
    transform,
)
from snowrecon_close104 import EX
from snowrecon_west104 import UNITS, pickle, source
from snowrecon_strip104 import load


def grouping(code, item):
    if code == "53033":
        return "contact_only"
    return "comparison matched" if item["group"] else "ownership_unverified"


def policy(st):
    return {
        file.name: read(D / (file.name + "-coverage.json"))
        for file in sorted((W / st).glob("[45]*"))
    }


def rank():
    history = read(D / "citations.json")
    cited = set(history["west"])
    excluded = {i for v in history["controls"] for i in v["lots"]}
    rows = []
    for st in UNITS:
        peaks = read(D / (st + "-corners.json"))
        for code, report in policy(st).items():
            if report["status"] != "processed":
                continue
            data = load(W / code / "private")
            eligible = {i for i in data if peaks.get(i, {}).get("reason") == "ranked"}
            groups = {data[i]["group"] for i in eligible if data[i]["group"]}
            lots = {
                i: x for i, x in data.items() if i in eligible or x["group"] in groups
            }
            for ids in c.components(lots, {i: x["q"] for i, x in lots.items()}):
                corners = eligible.intersection(ids)
                if not corners:
                    continue

                def height(i):
                    v = peaks[i]
                    return v["high_m"] - v["floor_triage"]["provisional_m"]

                root = max(corners, key=lambda i: (height(i), i))
                area = sh.union_all([data[i]["q"] for i in ids]).area
                group = grouping(code, data[root])
                pids = {data[i]["pid"] for i in ids}
                reason = (
                    EX
                    if pids & excluded
                    else (
                        "previously cited"
                        if data[root]["pid"] in cited
                        else group if group != "comparison matched" else "eligible"
                    )
                )
                rows.append(
                    dict(
                        corner=root,
                        county=report["county"],
                        state=st,
                        members=ids,
                        corner_count=len(corners),
                        area_m2=area,
                        above_m=height(root),
                        product=height(root) * area,
                        grouping=group,
                        reason=reason,
                        prior=len(pids & cited),
                    )
                )
            print(code, len(rows), flush=True)
    rows.sort(key=lambda x: (x["reason"] == EX, -x["product"], x["corner"]))
    if (D / "west-classes.json").exists():
        classes = read(D / "west-classes.json")
        for x in rows:
            if (
                x["reason"] == "eligible"
                and classes[x["corner"]]["recorded_class"] == "government"
            ):
                x["reason"] = "government class"
    top = [x for x in rows if x["reason"] == "eligible"][:20]
    for j, x in enumerate(top, 1):
        x["rank"] = j
    save(D / "west-blocks.json", rows)
    save(W / "west-top", top)
    print(
        Counter(x["reason"] for x in rows),
        [(x["county"], len(x["members"]), round(x["above_m"])) for x in top],
        flush=True,
    )


def compare(root, items, known):
    p = items[root]["p"]
    links = {}
    for i, x in items.items():
        if i == root or p.distance(x["p"]) > 5:
            continue
        t = c.contact(p, x["p"])
        reason = (
            "other or unknown group"
            if not known or x["group"] != known
            else (
                "no shared edge or permissible overlap"
                if not t["connected"]
                else "same group"
            )
        )
        links[i] = dict(**t, reason=reason)
    return links


def neighbourhood(block):
    root = block["corner"]
    code = root[:5]
    url, pid, key, where = source(code)
    data = load(W / code / "private")
    known = {root: data[root]}
    links = {}
    for depth in range(3):
        todo = set(known) - set(links)
        if not todo:
            break
        envelope = transform(
            edge.ll,
            sh.box(*sh.total_bounds([known[i]["p"] for i in todo])).buffer(15).envelope,
        )
        meta = query("neighbour fields", url)
        oid = next(x["name"] for x in meta["fields"] if x["type"] == "esriFieldTypeOID")
        fields = {x["name"].upper(): x["name"] for x in meta["fields"]}
        key = fields[key.upper()]
        pid = fields[pid.upper()]
        params = dict(
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, envelope.bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
            where=where,
        )
        ids = query("adjacent inventory", url + "/query", **params)["objectIds"]
        rows = {}
        for page in a.chunks(ids, 400):
            vs = query(
                "adjacent parcels",
                url + "/query",
                "POST",
                objectIds=",".join(map(str, page)),
                outFields=",".join([oid, pid, key]),
                f="geojson",
                outSR=4326,
                geometryPrecision=9,
                returnM="false",
                returnZ="false",
            )
            for v in vs["features"]:
                z = v["properties"]
                i = code + "-" + str(z[oid])
                rows[i] = dict(
                    p=c.geometry(v),
                    group=c.comparable(z[key]),
                    pid=str(z[pid] or "").strip(),
                )
        assert len(rows) == len(ids)
        for i in todo:
            links[i] = compare(i, rows, rows[i]["group"])
            for j, x in links[i].items():
                if x["reason"] == "same group" and j not in known:
                    if depth == 2:
                        x["reason"] = "outside three-lot reach"
                    else:
                        known[j] = rows[j]
    return links, {i: dict(p=x["p"], pid=x["pid"]) for i, x in known.items()}


def rings():
    folder = stage("cascade")

    def one(x):
        path = folder / x["corner"]
        if path.exists():
            return
        out = neighbourhood(x)
        with path.open("wb") as h:
            pickle.dump(out, h)
        print(x["rank"], len(out[0]), flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, read(W / "west-top")))


def operating():
    import snowrecon_rank66 as ski

    folder = stage("cascade")
    polygons = {
        i: transform(edge.ll, x["p"])
        for z in read(W / "west-top")
        for i, x in load(folder / z["corner"])[1].items()
    }
    ski.W = folder / "ski"
    ski.config()
    ski.footprints(polygons)
    save(
        D / "west-operating.json",
        {i: read(ski.h.folder(i) / "footprint") for i in polygons},
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
