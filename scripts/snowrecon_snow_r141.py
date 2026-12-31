"""Pre-registered depth evidence. Everything after extraction is offline."""

from pathlib import Path
import json, hashlib, re, os, math

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr141")
import numpy as np
import snowrecon_p1_bnb as bnb
import snowrecon_opportunity as opp
from snowrecon_free_base import r, core

C = opp.snow.CACHE
T = Path(os.getenv("R141_CACHE", Path.home() / ".cache/snowrecon/r141"))
VINTAGES = ["G02-12", "G02-22"]
FLOOR = 159.41
METHODS = [
    "regional",
    "G02-12 difference",
    "G02-12 ratio",
    "G02-22 difference",
    "G02-22 ratio",
    "same side",
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def extract():
    pins = {}

    def page(name, url):
        p = C / name
        if not p.is_file():
            p = T / name
        raw = p.read_bytes()
        pins[name] = dict(
            url=url,
            sha256=sha(raw),
            size=len(raw),
            **({"date": "2026-12-31"} if p.parent == T else {}),
        )
        return raw.decode()

    table = json.loads(
        page("amedas", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json")
    )
    j = opp.snow.JMA
    stations = {}
    excluded = {}
    for k, st in table.items():
        if not "11" <= k[:2] <= "24" or st["elems"][5] != "1":
            continue
        prec = {"15041": "12", "15076": "12", "24141": "23"}.get(k, k[:2])
        pref = page("pref" + prec, j + "select/prefecture.php?prec_no=" + prec)
        for spec in re.findall(r"viewPoint\('([^)]*)'\)", pref):
            kind, block, label, _, d, m, e, n, *_ = spec.split("','")
            if (
                label == st["kjName"]
                and [int(d), float(m)] == st["lat"]
                and [int(e), float(n)] == st["lon"]
            ):
                break
        else:
            raise ValueError(k)
        typ = "amd" if kind == "a" else "sfc"
        query = f"?prec_no={prec}&block_no={block}&year=&month=&day=&view=a4"
        html = page("normal" + k, j + f"view/nml_{typ}_ym.php" + query)
        if "表示可能な平年値がありません" in html:
            excluded[k] = "no normal"
            continue

        def cell(text):
            row = re.search(f'<th scope="row">{text}</th>(.*?)</tr>', html, re.S)
            cells = re.findall("<td[^>]*>(.*?)</td>", row[1])
            assert len(cells) == (14 if kind == "a" else 17) and "最深積雪" in html
            return cells[8 if kind == "a" else 9].strip()

        cm = cell("年")
        years = re.findall(r"\d{4}", cell("統計期間"))
        if not cm.isdigit() or years != ["1991", "2020"]:
            excluded[k] = dict(years=years, raw=cm)
            continue
        pt = [st[n][0] + st[n][1] / 60 for n in ("lon", "lat")]
        a = stations[k] = dict(
            id=k,
            station=label,
            point=pt,
            elevation=st["alt"],
            cm=int(cm),
            period="1991–2020",
            code=opp.snow.mesh_code(*pt[::-1]),
        )
        if (T / ("series" + k)).exists():
            raw = page("series" + k, j + "view/annually_" + typ[0] + ".php" + query)
            assert "最深積雪" in raw
            a["years"] = {}
            for row in re.findall("<tr[^>]*>(.*?)</tr>", raw, re.S):
                year = re.search(r">(\d{4})</a>", row)
                if not year or not 1991 <= int(year[1]) <= 2026:
                    continue
                vals = re.findall("<td[^>]*>(.*?)</td>", row)
                z = vals[10 if typ == "amd" else 16].strip()
                if z.isdigit():
                    a["years"][year[1]] = int(z)
    codes = {a["code"] for a in stations.values()}
    from unittest.mock import patch

    for src in VINTAGES:
        hashes = opp.tile_hashes(src).copy()
        for tile in sorted({c[:4] for c in codes}):
            name = f"{src}_{tile}-jgd_GML.zip"
            p = C / name
            if not p.exists():
                p = T / name
            h = sha(p.read_bytes())
            assert hashes.setdefault(tile, h) == h
            pins[name] = dict(
                url=opp.snow.MESH_URL.format(source=src) + name,
                sha256=h,
                size=p.stat().st_size,
                date="2026-12-31",
            )
            if not (T / name).exists():
                (T / name).symlink_to(p)
        with patch.object(opp.snow, "CACHE", T):
            vals = opp.snow.load_mesh(codes, hashes, source=src)
        for a in stations.values():
            a[src] = vals.get(a["code"])
    other = json.loads((T / "ancillary").read_bytes())
    for k, p in other.items():
        raw = (T / k).read_bytes()
        assert len(raw) == p["bytes"] and (not raw or sha(raw) == p["sha256"])
    return dict(
        stations=stations,
        excluded=excluded,
        pins=pins,
        ancillary=other,
        requests=len((T / "requests").read_text().splitlines()),
    )


def low(a):
    return a.get("id", "")[:2] in ("18", "19", "20", "21", "22") and a["elevation"] < 50


def estimate(a, stations):
    near = []
    for k, s in stations.items():
        if k == a.get("id"):
            continue
        km = core.hav_km(a["point"][::-1], s["point"][::-1])
        if km <= 40:
            near.append(dict(s, km=km))
    near.sort(key=lambda x: x["km"])
    same = [x for x in near if low(a) or not low(x)]
    out = {}
    for method, rows in [("regional", near), ("same side", same)]:
        q = bnb.fit(rows, a["elevation"], 0, 0)
        if q["status"] == "fit":
            out[method] = {
                k: q[k] for k in ("adjusted_cm", "slope_cm_m", "se_cm", "station")
            }
    residuals = {}
    for src in VINTAGES:
        residuals[src] = obs = {
            x["id"]: dict(difference=x["cm"] - x[src], ratio=x["cm"] / x[src])
            for x in near
            if x[src]
        }
        if not a[src] or len(obs) < 3:
            continue
        ids = list(obs)[:3]
        weights = [1 / max(x["km"], 0.1) for x in near if x["id"] in ids]
        for kind in ["difference", "ratio"]:
            shift = float(np.average([obs[k][kind] for k in ids], weights=weights))
            out[src + " " + kind] = dict(
                adjusted_cm=a[src] + shift if kind == "difference" else a[src] * shift,
                ids=ids,
            )
    return dict(
        methods=out,
        km={x["id"]: x["km"] for x in near},
        same=[x["id"] for x in same],
        residuals=residuals,
    )


def validate(stations):
    folds = {
        k: {
            m: q["adjusted_cm"] - x["cm"]
            for m, q in estimate(x, stations)["methods"].items()
        }
        for k, x in stations.items()
    }
    common = [k for k, v in folds.items() if len(v) == len(METHODS)]

    def metric(errors):
        return (
            dict(
                n=len(errors),
                rmse=math.sqrt(sum(x * x for x in errors) / len(errors)),
                bias=sum(errors) / len(errors),
            )
            if errors
            else None
        )

    stats = {
        m: dict(
            all=metric([v[m] for v in folds.values() if m in v]),
            common=metric([folds[k][m] for k in common]),
        )
        for m in METHODS
    }
    order = sorted(METHODS, key=lambda k: stats[k]["common"]["rmse"]) if common else []
    return dict(folds=folds, stats=stats, order=order)


def verdict(x, se, rmse):
    if x is None:
        return "Indeterminate"
    if x >= FLOOR and x - se >= FLOOR - 10:
        return "Supported"
    if FLOOR - x > rmse:
        return "Below floor"
    return "Indeterminate"


def evaluate(a, raw, loo):
    jma = a["jma"]
    for k, p in jma["pins"].items():
        assert raw["pins"][k]["sha256"] == p["sha256"], k
    j = jma["evidence"]
    x = dict(point=a["station"]["point"], elevation=j["base_m"], **j["mesh"])
    q = estimate(x, raw["stations"])
    assert q["methods"]["regional"]["adjusted_cm"] == j["adjusted_cm"]
    best = loo["order"][0] if loo["order"] else None
    rmse = loo["stats"][best]["common"]["rmse"] if best else None
    obs = q["methods"].get(best, {})
    value = obs.get("adjusted_cm")
    floors = {src: a["snow"][src]["v1"]["required_cm"] for src in VINTAGES}
    for res in q["methods"].values():
        res["margins"] = {src: res["adjusted_cm"] - f for src, f in floors.items()}
    annual = {}
    for k in q["same"][:3]:
        s = raw["stations"][k]
        shift = (
            q["methods"]["same side"]["slope_cm_m"] * (x["elevation"] - s["elevation"])
            if "same side" in q["methods"]
            else x["G02-12"] - s["G02-12"]
        )
        annual[k] = {yr: z + shift for yr, z in s.get("years", {}).items()}

    def count(series):
        def hits(lo, hi):
            vals = [z for d in series for y, z in d.items() if lo <= int(y) <= hi]
            n = sum(v >= FLOOR for v in vals)
            return dict(hits=n, n=len(vals), share=n / len(vals) if vals else None)

        return [hits(1991, 2020), hits(2021, 2026), hits(1991, 2026)]

    return dict(
        **q,
        **x,
        floors=floors,
        annual=annual,
        frequency={
            **{k: count([y]) for k, y in annual.items()},
            "pooled": count(annual.values()),
        },
        verdict=verdict(value, obs.get("se_cm", rmse), rmse),
        lower=value - obs.get("se_cm", rmse) if value is not None else None,
    )


def observations():
    product = r.inputs.SNOW_OBS_R141
    return r.inputs.payload(product, json.loads((r.ROOT / product).read_bytes()))


def evidence(raw, neighbour):
    import snowrecon_trials_r141 as b

    controls = b.seeds()
    loo = validate(raw["stations"])
    if not loo["order"] or loo["stats"][loo["order"][0]]["common"]["rmse"] > 30:
        raise ValueError("station evidence cannot settle the floor here")
    sites = {}
    for k, a in {
        **{i: x for i, x in neighbour["cards"].items() if x["status"] == "pass"},
        **controls,
    }.items():
        q = evaluate(a, raw, loo)
        q.update(
            original=k in controls,
            town=a["town"],
            notice=a["notice"],
            lots=a["lots"],
            travel=a["travel"],
            median=a["station"]["median"],
            p25=a["station"]["p25"],
            headroom=a["station"]["median"] - 150,
            road=a["station"]["road_m"],
            ski_m=a["ski_m"],
            piste_m=a["piste_m"],
            steep=a["terrain"]["steep_pct"],
            longest=a["terrain"]["longest_16_m"],
            above_lift=a["above_lift_m2"],
            above_return=a["terrain"]["above_m2"],
            point=a["station"]["point"],
            lift=a["lift"]["line"],
            reference=a["station"]["reference"],
            area_overlap=a["ski_overlap_m2"],
            mesh_high_risk=a["jma"]["evidence"]["mesh_high_risk"],
        )
        sites[k] = q
    return dict(loo=loo, sites=sites)


def package(neighbour, census, aka, biei):
    raw = observations()
    facts = evidence(raw, neighbour)
    old = r.read("free_base")
    for k, x in facts["sites"].items():
        p = old["parcels"] if x["original"] else neighbour["parcels"]
        x["footprints"] = [p[i]["geometry"] for i in x["lots"]]
        x["refs"] = [p[i]["ref"] for i in x["lots"]]
    facts.update(
        neighbours=neighbour,
        census=census,
        aka=aka,
        biei=biei,
        source_sha256=sha(
            (r.ROOT / "data/snowrecon_r141_observations.json").read_bytes()
        ),
        station_data=raw["stations"],
        ancillary=raw["ancillary"],
        http=raw["requests"],
        status="Survey only. No registry orders or owner grouping. Resort and club ownership, assessed value, improvements, winter rights and sale status unknown. 寿都町 147 pending during outage.",
        warning="These meshes can incorporate the held-out stations. Leaving a station out of the correction cannot remove it from a published mesh. The error is not independent validation at a new slope.",
    )
    return facts


def publish(*args):
    d = package(*args)
    r.save(r.ROOT / r.inputs.SNOW_R141, r.inputs.stamped(r.inputs.SNOW_R141, d))


def main():
    from unittest.mock import patch
    from functools import lru_cache
    import snowrecon_trials_r141 as b
    import snowrecon_pool_r141 as c

    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--observations", action="store_true")
    if parser.parse_args().observations:
        product = r.inputs.SNOW_OBS_R141
        raw = extract()
        if (r.ROOT / product).exists():
            assert raw == observations(), "source drift, review before replacing pins"
        r.save(r.ROOT / product, r.inputs.stamped(product, raw))
        return

    with r.guard(), patch.object(b.lidar, "load", b.belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        assert extract() == observations()
        d = b.prev.source()
        assert b.m.controls(d, b.prev.parts_of(d)) == r.read("free_base")["controls"]
        for a in [*b.seeds().values(), r.read("tbar_road")["fit"]["site"]]:
            assert b.prev.snow(a) == a["jma"]
        a = evidence(observations(), {"cards": {}})
        locations = {
            x["town"] for x in a["sites"].values() if x["verdict"] != "Below floor"
        }
        assert locations == {"小樽市"}, "review the survey queue"
        neighbourhood = b.neighbours(b.survey())
        census = c.census()
        print("Before terrain", len(census["pool"]), census["widened"], flush=True)
        c.run(census)
        publish(
            neighbourhood, census, c.review_pool(census), c.review_pool(census, True)
        )


if __name__ == "__main__":
    main()
