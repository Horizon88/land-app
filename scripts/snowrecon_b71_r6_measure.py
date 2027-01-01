"""Join verified whole lot geometries, never labels, to the pre-registered windows."""

from snowrecon_b71_r6 import *
import snowrecon_honshu_sweep as s
import snowrecon_hok_b71 as h
import numpy as np
from functools import lru_cache

s.configure()
census = read(CENSUS)
sweep = read("scripts/snowrecon_honshu_sweep_sources.json")


def lots(k):
    arc = census["archive"][k]
    assert arc["status"] == "verified"
    if k.startswith("01"):
        p = h.m.archive(k)
        assert p[1]["sha256"] == arc["sha256"]
        return sh.STRtree([g for g, _ in h.m.few.b.whole_lots(h.m.r.v.fringe.stream(p[0]))])
    assert (
        s.sha(s.ROOT / (k + ".lots")) == sweep["moj"][k]["lots_sha256"]
        and sweep["moj"][k]["sha256"] == arc["sha256"]
    )
    return s.g.c.lots(k)[1]


def gather():
    out = {}
    queue = defaultdict(list)
    for x in census["seeds"]:
        if x["outcome"] == "queued":
            for k, v in x["archives"].items():
                if v == "verified":
                    queue[k].append(x)
    prior = read("docs/snowrecon_honshu_sweep.json")["towns"]
    for k, group in queue.items():
        guard()
        tree = lots(k)
        prev = {r[0] for f in ("lots", "under_size") for r in prior.get(k, {}).get(f, [])}
        for x in group:
            g = sh.union_all(
                [sh.force_2d(sh.geometry.shape(v["geometry"])) for v in [x] + x["runs"] + x["lifts"]]
            )
            win = s.core.from_metres(s.core.to_metres(g, 32654).buffer(50), 32654)
            ids = sorted(tree.query(win, predicate="intersects"))
            around = set(
                int(i)
                for j in ids
                for i in tree.query(tree.geometries[j], predicate="dwithin", distance=0.00009)
            )
            m = s.core.to_metres(tree.geometries[ids], 32654)
            site = sh.union_all(m)
            rows = {}
            for j in sorted(around):
                q = tree.geometries[j]
                p = s.core.to_metres(q, 32654)
                if p.distance(site) > 5:
                    continue
                rows[h.m.few.c.digest(q)] = dict(
                    index=int(j),
                    area=p.area,
                    member=j in ids,
                    prior=j in prev,
                    gap=p.distance(site),
                    geometry=sh.geometry.mapping(q),
                )
            out[x["id"]] = dict(code=k, window=sh.geometry.mapping(win), rows=rows)
            print(k, x["name"], len(ids), len(rows), sum(r["prior"] for r in rows.values()), flush=True)
        write(T / "hits", out)


def restore():
    for pref in ("05", "03"):
        for k in ["A12", "A13"]:
            n = f"{k}-15_{pref}_GML.zip"
            p = T / n
            if not p.exists():
                retrieve(f"https://nlftp.mlit.go.jp/ksj/gml/data/{k}/{k}-15/{n}", p)
            assert s.sha(p) == sweep["sha256"][n]
            print(n, p.stat().st_size, flush=True)


def sources():
    pins = {}
    for p in ["02", "05", "03", "06"]:
        for k, year, suffix in [("A45", 24, "_SHP"), ("A09", 18, "_GML"), ("A29", 19, "_GML")]:
            n = f"{k}-{year}_{p}{suffix}.zip"
            u = f"https://nlftp.mlit.go.jp/ksj/gml/data/{k}/{k}-{year}/{n}"
            dest = T / n
            try:
                if not dest.exists():
                    retrieve(u, dest)
                pins[n] = dict(url=u, sha256=s.sha(dest))
            except PermissionError:
                raise
            except Exception as exc:
                pins[n] = dict(url=u, error=str(exc))
            write(T / "geoPins", pins)
            print(n, pins[n], flush=True)


def osm():
    import osmium

    for name, p in [
        ("hok", Path.home() / ".cache/snowrecon/hok-b71-r5/hokkaido.osm.pbf"),
        ("north", T / "tohoku.osm.pbf"),
    ]:
        if (T / name).exists():
            continue
        layers = defaultdict(list)
        boxes = [
            sh.geometry.shape(x["window"]).buffer(0.15)
            for x in read(T / "hits").values()
            if x["code"].startswith("01") == (name == "hok")
        ]
        mask = sh.union_all(boxes)
        sh.prepare(mask)
        for f in (
            osmium.FileProcessor(p)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(
                osmium.filter.KeyFilter("building", "landuse", "disused:building", "abandoned:building")
            )
        ):
            if not f.is_closed() or len(f.nodes) < 4:
                continue
            if not sh.contains_xy(mask, f.nodes[0].lon, f.nodes[0].lat):
                continue
            if (
                f.tags.get("abandoned:building")
                or f.tags.get("disused:building")
                or f.tags.get("building") in ("ruins", "abandoned", "disused")
            ):
                k = "derelict"
            elif f.tags.get("building") not in (None, "no"):
                k = "building"
            elif f.tags.get("landuse") in ("residential", "winter_sports"):
                k = "development"
            else:
                continue
            layers[k].append(sh.Polygon([(pt.lon, pt.lat) for pt in f.nodes]).buffer(0).wkb_hex)
        print(name, {k: len(v) for k, v in layers.items()}, flush=True)
        write(T / name, dict(pin=s.sha(p), layers=layers))
