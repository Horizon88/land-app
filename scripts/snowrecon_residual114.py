"""Montana residual review and the last twelve Oregon catalog checks."""

import json
import sys
from datetime import datetime, timezone
from unittest.mock import patch

import snowrecon_queue113 as prior
from snowrecon_queue113 import TEMP, W, data, prev, read, save, scan, sh, transform

D = prior.D.parent / "residual114"
RANKS = (4, 5, 31, 32, 33, 16, 17)
OLD = {r["rank"]: r for r in data("queue113/queue") if r["rank"] in RANKS}


def prepare():
    with patch.object(prior, "SOURCES", {n: prior.SOURCES[n] for n in RANKS}):
        if not (TEMP / "flags.json").exists():
            prior.records()
        prior.masks()


def lookup(key, url, params=None):
    a = prior.reader()
    dest = W / key
    if not dest.exists():
        stamp = datetime.now(timezone.utc).isoformat()  # noqa: UP017
        try:
            result = a.request(url, params)
        except a.requests.RequestException as e:
            result = {"error": type(e).__name__}
        save(dest, dict(utc=stamp, response=result, **a.records()[-1]))
    return read(dest)


def catalog(key, g):
    a = prior.reader()
    return lookup(
        key,
        a.nw.TNM,
        {
            "bbox": ",".join(map(str, g.envelope.buffer(0.0001).bounds)),
            "datasets": "Digital Elevation Model (DEM) 1 meter",
            "max": 100,
        },
    )


def acquire():
    print(catalog("tnm5", prior.shapes(5)).get("http"))
    with patch.object(prior, "ROWS", [31, 32, 33]):
        prior.acquire()


def oregon():
    import snowrecon_warners96 as or96

    root = W / "or"
    root.mkdir(exist_ok=True)
    rows = read(prior.Path("data/snowrecon_us_warners96/layouts.json"))

    def fetch(key, url, params):
        return lookup("or/" + key, url, params)["response"]

    def check(idx):
        _, x = list(rows.items())[idx]
        lots = []
        for member in x["members"]:
            code = member[:5]
            field = or96.v.source(code)[1]
            lot = or96.feature(member)["lot"]
            data = fetch(
                member,
                or96.a.urls[code] + "/query",
                {
                    "where": f"{field}='{lot}'",
                    "outFields": field,
                    "outSR": 4326,
                    "f": "geojson",
                },
            )
            if not data["features"]:
                data = fetch(
                    "record" + member,
                    or96.a.urls[code] + "/query",
                    {
                        "where": "1=1",
                        "orderByFields": "OBJECTID",
                        "resultOffset": int(member[6:]),
                        "resultRecordCount": 1,
                        "outFields": field,
                        "outSR": 4326,
                        "f": "geojson",
                    },
                )
                assert " ".join(data["features"][0]["properties"][field].split()) == lot
            assert data["features"]
            lots.extend(sh.geometry.shape(t["geometry"]) for t in data["features"])
        g = sh.union_all(lots)
        r = catalog("or/tnm" + str(idx + 1), g)
        current = {t["downloadURL"] for t in r["response"].get("items", [])}
        known = {t["url"] for t in x["usgs"]["tiles"]}
        print(idx + 1, r.get("http"), len(current), len(current - known), flush=True)

    for i in range(10, 22):
        check(i)


def splits():
    flags = read(TEMP / "flags.json")
    groups = {}
    for i in RANKS:
        for k, label in zip(prior.geom(i), OLD[i]["lots"]):
            b = OLD[i]["records"][label]["block"]
            assert (
                flags[k]["block"]
                and groups.setdefault(b, flags[k]["block"]) == flags[k]["block"]
            )
    assert len(set(groups.values())) == len(groups)
    jobs = {}
    for i in (31, 32, 33):
        k, p = list(prior.geom(i).items())[-1]
        jobs[OLD[i]["lots"][-1]] = (i, {k: p})
    pieces = [next(iter(jobs[key][1].values())) for key in jobs]
    edges = [
        a.boundary.intersection(b.boundary).length
        for a, b in (
            (pieces[0], pieces[1]),
            (pieces[0], pieces[2]),
            (pieces[1], pieces[2]),
        )
    ]
    assert edges[:2] == [0, 0] and edges[2] > 0
    jobs["M20+M21"] = (33, {**jobs["M20"][1], **jobs["M21"][1]})
    k, p = next(iter(jobs.pop("M19")[1].items()))
    for n, part in enumerate(sh.get_parts(p), 1):
        jobs["M19." + str(n)] = (31, {k: part})
    sub = W / "travelwork"
    sub.mkdir(exist_ok=True)
    shapes = {
        key: sh.geometry.mapping(
            transform(scan.edge.ll, sh.union_all(list(polys.values())))
        )
        for key, (i, polys) in jobs.items()
    }
    save(sub / "shapes", shapes)
    with patch.object(prev.m.b, "W", sub):
        prev.m.b.travel()
    sw = prev.pinned()
    for key, (i, polys) in jobs.items():
        if (W / (key + ".result")).exists():
            continue
        # A subset cannot acquire a closer run or boundary than its parent.
        assert all(not any(OLD[j]["operating"].values()) for j in (31, 32, 33))
        geo = sh.geometry.shape(shapes[key])
        with (
            patch.dict(prior.ROWS, {i: {"rank": i, "lots": key.split("+")}}),
            patch.object(prior, "geom", return_value=polys),
            patch.object(prior, "shapes", return_value=geo),
            patch.object(prior.idaho.r, "checkmap", return_value=OLD[i]["operating"]),
        ):
            save(W / "travel", {str(i): read(sub / "travel")[key]})
            r = prior.evaluate(i, sw)
        for v in r["records"].values():
            v["resort_match"] = bool(v.pop("operator"))
            v["block"] = "B6"

        print(key, r["status"], r["reason"], flush=True)
        save(W / (key + ".result"), r)


def permits():
    for i, q in enumerate(
        [
            '"ski" AND "special use" AND "forest service" type:"Feature Service"',
            '"special uses" AND "USFS" type:"Feature Service"',
            '"Big Sky" AND "Nordic" type:"Feature Service"',
        ]
    ):
        x = lookup(
            "permit" + str(i),
            "https://www.arcgis.com/sharing/rest/search",
            {"q": q, "f": "json", "num": 50},
        )
        print(
            i,
            x.get("http"),
            x["response"].get("total"),
            [v["title"] for v in x["response"].get("results", [])][:10],
            flush=True,
        )


def review():
    import pyproj

    P = pyproj.Transformer.from_crs(4326, 32612, always_xy=True).transform
    g = transform(P, prior.shapes(4))
    h = prior.Path.home() / ".cache/snowrecon"
    features = {}
    for k, f in [
        ("runs", h / "honshu-retry/runs.geojson"),
        ("lifts", h / "honshu-retry/lifts.geojson"),
        ("areas", next(h.glob("openskimap/78b31b*.geojson"))),
    ]:
        hits = []
        with f.open("rb") as src:
            for line in src:
                if b"-111." not in line or not line.startswith(b'{"geometry"'):
                    continue
                x = json.loads(line.strip().rstrip(b","))
                s = sh.force_2d(sh.geometry.shape(x["geometry"]))
                if not s.intersects(prior.shapes(4).envelope.buffer(0.15)):
                    continue
                t = transform(P, s)
                v = x["properties"]
                if v.get("status") != "operating":
                    continue
                hits.append(
                    {
                        "gap_m": g.distance(t),
                        "inside_m": g.intersection(t).length,
                        "id": v["id"],
                        "name": v.get("name"),
                        "kind": s.geom_type,
                        "uses": v.get("uses", v.get("activities")),
                        "status": v["status"],
                    }
                )
        features[k] = min(hits, key=lambda x: x["gap_m"])
        if k == "areas":
            features["polygon"] = min(
                (v for v in hits if "Polygon" in v["kind"]), key=lambda v: v["gap_m"]
            )
        if k == "runs":
            assert sum(t["gap_m"] == 0 for t in hits) == 1
    trail = features["runs"]
    assert trail["name"] == "Ralph's Outlook" and trail["uses"] == ["nordic"]
    for way in (371296766, 371296758):
        key = str(way)
        if not (W / key).exists():
            a = prior.reader()
            tags = a.request(
                "https://api.openstreetmap.org/api/0.6/way/" + key + ".json"
            )["elements"][0]["tags"]
            save(W / key, {"response": tags})
        tags = read(W / key)["response"]
        assert (
            tags["name"] == trail["name"]
            and tags["network"] == "LoneMountain"
            and "operator" not in tags
        )
    counts = [read(W / f"permit{i}")["response"]["total"] for i in range(3)]
    assert counts == [4, 23, 1]
    save(
        D / "review.json",
        dict(
            rank=4,
            features=features,
            network="LoneMountain",
            ways=[371296766, 371296758],
            management="unknown",
            permit_search_counts=counts,
            permit_boundary="unknown",
            status="unresolved",
            reason="Operating Nordic trail crosses the lot. Network identified, legal operator and permit extent unresolved.",
            **{k: OLD[4][k] for k in ["travel", "terrain", "records"]},
        ),
    )


def discretion(t):
    if (
        t["above_floor_m"] is None
        or t["above_floor_m"] < 0
        or t["days"] < 3
        or not t["peak_reachable"]
        or t["road_m"] > 1000
    ):
        return None
    misses = [150 - t[k] for k in ("return_m", "vertical_m", "relief_m") if t[k] < 150]
    return misses[0] if len(misses) == 1 and misses[0] <= 5 else None


def mt():
    rows = []
    for i in RANKS[1:]:
        old = OLD[i]
        polygons = prior.geom(i)
        bylabel = dict(zip(old["lots"], polygons.values()))
        for k, v in old["edges"].items():
            for j, m in v.items():
                assert bylabel[k].boundary.intersection(bylabel[j].boundary).length == m
        row = {
            k: old[k] for k in ("rank", "lots", "records", "travel", "edges", "prior")
        }
        if i == 5:
            check = read(W / "tnm5")
            assert check["http"] == 504
            row.update(
                status="unresolved",
                utc=check["utc"],
                reason=f"TNM HTTP 504. Buffered footprint exceeds verified coverage by {old['uncovered_m2']} m². Pending lidar.",
            )
        elif i in (16, 17):
            assert bylabel["M11"].intersection(bylabel["M33"]).area == old["overlap_m2"]
            row.update(
                status="disconnected",
                reason=f"M11 and M33 share 0 m of edge despite {old['overlap_m2']} m² overlap. No connected three-lot path.",
            )
        else:
            pair = next(r for r in data("queue113/queue") if r["rank"] == 30)
            assert all(pair["records"][k] == row["records"][k] for k in pair["lots"])
            assert pair["edges"]["M17"]["M18"] == row["edges"]["M17"]["M18"]
            row.update(
                status="split",
                reason=f"B5 retains rank 30’s M17 + M18 return of {pair['terrain']['return_m']} m. B6 measured separately. "
                + {
                    31: "M19 has two disconnected pieces.",
                    32: "M20 also tested with M21.",
                    33: "M21 also tested with M20.",
                }[i],
            )
        rows.append(row)
    save(D / "resolution.json", rows)
    layouts = []
    for key in ["M19.1", "M19.2", "M20", "M21", "M20+M21"]:
        r = read(W / (key + ".result"))
        assert r["status"] == "done"
        t = r["terrain"]
        t["trigger"] = prior.trigger(t)
        assert not t["trigger"] and discretion(t) is None
        r["reason"] = (
            r["reason"]
            .replace("return_m", "Return")
            .replace("vertical_m", "supported vertical")
            .replace("relief_m", "relief")
        )
        if key.startswith("M19"):
            parts = sh.get_parts(list(prior.geom(31).values())[-1])
            r["area_m2"] = parts[int(key[-1]) - 1].area
        else:
            r["area_m2"] = sum(
                list(prior.geom(i).values())[-1].area
                for i in (32, 33)
                if OLD[i]["lots"][-1] in key
            )
        layouts.append(r)
    save(D / "layouts.json", layouts)


def publish():
    rows = []
    for i, x in enumerate(
        list(read(prior.Path("data/snowrecon_us_warners96/layouts.json")).values())[
            10:22
        ],
        11,
    ):
        log = read(W / "or" / f"tnm{i}")
        assert log["host"] == "tnmaccess.nationalmap.gov"
        known = {t["url"] for t in x["usgs"]["tiles"]}
        assert not x["controls_pass"]
        http = log.get("http")
        if http == 200:
            urls = {t["downloadURL"] for t in log["response"]["items"]}
            assert urls == known and x["usgs"]["missing"] > 0
            reason = "Unchanged USGS product. No new native coverage."
        else:
            assert http == 504 or log["response"]["error"] in (
                "SSLError",
                "ReadTimeout",
            )
            reason = "Catalog unavailable. Coverage unknown."
        rows.append(
            {
                "rank": i,
                "utc": log["utc"],
                "http": http or log["response"]["error"],
                "status": "pending lidar",
                "reason": reason,
                "previous_missing": x["usgs"]["missing"],
                "required": x["usgs"]["required"],
                "travel": x["getting_there_km"],
                "controls_pass": False,
            }
        )
    save(D / "oregon.json", rows)
    logs = [json.loads(line) for line in (W / "meter").read_text().splitlines()]
    stages = [read(p) for p in TEMP.glob("*-requests.json")]
    req = [x for v in stages for x in v["requests"]]
    control = prev.folder("mt")
    total = (
        sum(v["reserved"] for v in stages)
        + sum(v["bytes"] for v in logs)
        + int((control / "bytes").read_text())
    )
    minimum = min(
        [x["free_bytes"] for x in req]
        + [x["before"] for x in logs]
        + list(map(int, (control / "disk").read_text().split()))
    )
    assert total < 2**30 and minimum >= 6 * 2**30
    assert read(W / "controls.json") == data("idwa110/controls")
    ravalli = data("mtqueue111/stop-105")["best"]
    assert (
        ravalli["drop_m"] == 163.6060791015625
        and ravalli["road_m"] == 359.27110475571095
    )
    save(
        D / "audit.json",
        {
            "bytes": total,
            "minimum_free": minimum,
            "tnm": sum(r["host"] == "tnmaccess.nationalmap.gov" for r in logs),
        },
    )


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()
