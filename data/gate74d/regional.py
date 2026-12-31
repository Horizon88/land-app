from sites import *
from grid import us, cached, patch
import json
from functools import lru_cache


def hint(s):
    grid = load(D / "nodes.json.gz") if s == "UT" else read(OLD / (s + ".json"))
    code = grid["epsg"]
    if s == "AK":
        stations = {a["id"]: a for a in alaska()}
    else:
        with patch.object(us.sl, "fetch", cached):
            stations = {
                k: dict(lat=y, lon=x) for k, (_, _, (y, x)) in us.inventory().items()
            }
    data = dict(
        spacing_m=2000,
        stations=stations,
        fits=grid["nodes"],
        nodes=[
            (a["x"] // 2000, a["y"] // 2000, j) for j, a in enumerate(grid["nodes"])
        ],
    )
    area, halo = gate.search_hint(data, project(4326, code))
    dump(
        OUT / (s + "-hint.json.gz"),
        dict(
            epsg=code,
            area_m2=area.area,
            halo_m2=halo.area,
            nodes=len(grid["nodes"]),
            halo=sh.geometry.mapping(halo),
        ),
    )
    print(s, len(grid["nodes"]), halo.area / 1e6, flush=True)


def ranked():
    rows = []
    for p in sorted(DOC.glob("*/UT-WASATCH*.json")):
        d = read(p)
        if d.get("rank") in [252, 253, 279, 426]:
            rows.append(d)
    rows.extend(
        v
        for k, v in read("data/snowrecon_us_rank_mt68/sites.json").items()
        if v.get("rank") == 524
    )
    rows.extend(v for v in read(DOC / "us70/index.json")["utah"] if v["rank"] == 591)
    result = {}
    for v in rows:
        f = v.get("fit", v)
        origin = v["centroid"] if "centroid" in v else [f["lon"], f["lat"]]
        fit = gate.site_fit(sh.Point(origin))
        assert fit["r2"] == f["r2"] and fit["status"] == "floor_near_miss"
        result[v["id"]] = dict(
            rank=v["rank"],
            fit=fit,
            travel=v.get("travel_km", v.get("getting_there_km")),
        )
    nv = next(
        r
        for r in read(DOC / "r2-shadow/nv.json")["rows"]
        if r["snowrecon_id"] == "R2-NV-8090013"
    )
    fit = gate.site_fit(sh.geometry.shape(nv["geometry"]))
    assert fit["n"] == 4 and fit["status"] == "no_R0_floor"
    result[nv["snowrecon_id"]] = dict(fit=fit)
    save(OUT / "ranks.json", result)


def revisit(s):
    old = read(OLD / (s + "-triage.json"))
    shapes = read(PRE / (s + "-blocks"))
    code = 3338 if s == "AK" else 32611
    ll = project(code, 4326)
    lots = {k: sh.geometry.shape(v) for k, v in shapes["lots"].items()}
    rows = {}
    for k, v in old.items():
        p = sh.union_all([lots[key] for key in k.split("+")])
        poly = transform(ll, p)
        fit = gate.site_fit(poly)
        r = dict(
            fit=fit, land=v["rule10"], basis=v["basis"], travel=v["getting_there_km"]
        )
        if s == "AK":
            local = fits("AK", *poly.centroid.coords[0])
            r.update(ghcn_only=local, status="AK-0 unverified", result=fit["status"])
        else:
            r.update(
                result=gate.decision(
                    {},
                    fit,
                    native_verified=False,
                    lots=[],
                    cat_clear=False,
                    descent_clear=False,
                    land=r["land"],
                )
            )
        rows[k] = r
    dump(OUT / (s + "-blocks.json.gz"), rows)
    print(s, Counter(v["result"] for v in rows.values()), flush=True)


if __name__ == "__main__":
    pinned()
    ranked()
    for s in ["NV", "AK"]:
        revisit(s)
    for s in ["UT", "NV", "AK"]:
        hint(s)
