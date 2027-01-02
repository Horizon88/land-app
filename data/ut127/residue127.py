import subprocess, json


def prior(k):
    return json.loads(
        subprocess.check_output(
            ["git", "show", "5d16cd2c:docs/snowrecon_us/ends123/" + k + ".json"]
        )
    )


def inputs():
    E = {k: v for k, v in prior("ends").items() if v["range"] in ("Front", "Castles")}
    B = {k: v for k, v in prior("blocks").items() if v["best"] in E}
    return E, B


from lane127 import m, run, requests, sh, load
import snowrecon_mt121 as mt
from itertools import combinations


def select():
    E, B = inputs()
    used = {i for v in prior("roles").values() if v["trace"] in E for i in v["lots"]}
    reserved = {
        i
        for e in E.values()
        if e["range"] == "Front" and e["rank"] in (78, 176)
        for i in e["crossed_m"]
    }
    seen = set()
    rows = {}
    for key, b in sorted(
        B.items(),
        key=lambda p: (
            -p[1]["pre"]["n"],
            -E[p[1]["best"]]["median_m"],
            p[1]["nf_m"] > 5,
            len(p[0]),
        ),
    ):
        ids = set(key.split("+"))
        reason = (
            "UsaA"
            if ids & reserved
            else (
                "screened #793"
                if ids & used
                else (
                    "overlap selected"
                    if ids & seen
                    else (
                        "pending cap"
                        if len([v for v in rows.values() if v["status"] == "selected"])
                        >= 12
                        else "selected"
                    )
                )
            )
        )
        if reason == "selected":
            seen.update(ids)
        rows[key] = dict(
            **b,
            status=reason,
            excluded_neighbors=sorted(set(b["adjacent"]) & (reserved | used))
        )
    return rows


def missing():
    rows = select()
    ids = sorted(
        {
            i
            for key, v in rows.items()
            if v["status"] == "selected"
            for i in key.split("+") + v["adjacent"]
            if i not in v["excluded_neighbors"]
        }
    )
    print(len(ids), ids, flush=True)
    assert not (m.W / "geometry").exists()
    with run.live():
        data = requests.get(
            mt.MT + "/query",
            params=dict(
                f="geojson",
                where="PARCELID IN (" + ",".join("'" + i + "'" for i in ids) + ")",
                outFields="PARCELID",
                outSR=4326,
                geometryPrecision=9,
            ),
        ).json()
        features = data["features"]
        geo = {
            x["properties"]["PARCELID"]: x["geometry"]
            for x in features
            if x["geometry"]
        }
        assert len(geo) == len(features)
        (m.W / "geometry").write_text(json.dumps(geo))
        print("missing", set(ids) - set(geo))


from lane127 import f, Path
from snowrecon_gate2_private import feature
import snowrecon_search_gate2 as gate
import gzip
from functools import lru_cache


def traces():
    E = load("ends") if (m.D / "ends.json").exists() else inputs()[0]
    out = {}
    for line in gzip.open("docs/snowrecon_us/site91/paths.jsonl.gz"):
        x = json.loads(line)
        if x["id"] in E:
            out[x["id"]] = feature(x)["geometry"]
    assert set(out) == set(E)
    return out


def single(g):
    if g.geom_type != "Polygon" or g.is_empty:
        return dict(status="component review")
    fit = mt.fit(g)
    return dict(**fit, status=gate.floor_status(fit))


def calculate():
    E, B = inputs()
    mt.gate.sl.fetch = mt.cached
    raw = json.loads((m.W / "geometry").read_text())
    parts = {i: mt.q.c.geometry(dict(geometry=g)) for i, g in raw.items()}
    rings = prior("rings")
    lines = traces()

    @lru_cache(None)
    def road(ids):
        return mt.road(sh.union_all([parts[i] for i in ids]))

    table = select()
    out = {}
    trips = []
    for key, v in table.items():
        if v["status"] != "selected":
            continue
        base = tuple(key.split("+"))
        e = E[v["best"]]
        path = mt.transform(mt.edge.xy, sh.geometry.shape(lines[v["best"]]))
        adj = [i for i in v["adjacent"] if i not in v["excluded_neighbors"]]
        assert all(
            any(rings[j]["contacts"].get(i, {}).get("eligible") for j in base)
            for i in adj
        )
        seq = e["range"] + str(e["rank"])
        variants = []
        for n in range(min(5 - len(base), len(adj)) + 1):
            for add in combinations(adj, n):
                ids = base + add
                g = sh.union_all([parts[i] for i in ids])
                lengths = {i: path.intersection(parts[i]).length for i in ids}
                for i in base:
                    assert abs(lengths[i] - e["crossed_m"][i]) < 1e-5
                roles = {i: ["return"] if lengths[i] > 0 else [] for i in ids}
                for i in ids:
                    for tag, pt in [
                        ("upper", path.coords[0]),
                        ("lower", path.coords[-1]),
                    ]:
                        if parts[i].covers(sh.Point(pt)):
                            roles[i].append(tag)
                distance = road(ids)
                for i in add:
                    without = road(tuple(j for j in ids if j != i))
                    if (
                        distance is not None
                        and distance <= 1000
                        and without is not None
                        and without > 1000
                    ):
                        roles[i].append("road proxy")
                    if not roles[i]:
                        roles[i].append("centroid_only")
                # Geographic desk prefilter. No proxy is proof of route usage.
                fit = single(g)
                if not add:
                    own = fit
                    trips.append(
                        [
                            seq,
                            None,
                            None,
                            sh.geometry.mapping(mt.transform(mt.edge.ll, g)),
                        ]
                    )
                variants.append(
                    dict(
                        lots=ids,
                        track_m=lengths,
                        roles=roles,
                        road_m=distance,
                        pre=fit,
                        governing=own,
                        parts=len(sh.get_parts(g)),
                        outside_m=path.difference(g).length,
                    )
                )
        print(
            seq,
            own.get("sixth_km"),
            [(x["pre"].get("n"), x["road_m"]) for x in variants],
            flush=True,
        )
        out[seq] = dict(
            trace=v["best"],
            block=key,
            variants=variants,
            measured=False,
            lead=False,
            label=None,
            rule10="unresolved",
            right="unknown",
        )
    m.save("layouts", out)
    m.save("blocks", table)
    m.save("ends", E)
    m.save(
        "neighbors",
        {
            i: rings[i]
            for k, b in table.items()
            if b["status"] == "selected"
            for i in k.split("+")
        },
    )
    data = f.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut127", trips)]
    )
    m.save("travel", {k: f.travel(data, k) for k, *_ in trips})


if __name__ == "__main__":
    with run.live():
        calculate()
