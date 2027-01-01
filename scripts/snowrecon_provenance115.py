"""Read-only audit of reported terrain figures, with isolated native replays."""

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import snowrecon_queue113 as q
from snowrecon_queue113 import W, data, prev, read, save, sh

D = q.D.parent / "provenance115"


def src(name):
    return read(Path("data") / (name + ".json"))


RUBY = next(
    k
    for k, v in src("nv91/review")["options"].items()
    if v.get("alternate")
    and v.get("lidar", {}).get("inputs", {}).get("return_15_25_m") == 157.402587890625
)


def frames():
    return {
        **src("snowrecon_us_id79/audit")["windows"],
        "Park": data("site93/park")["grid"],
        "Ruby": src("nv91/review")["options"][RUBY]["lidar"]["grid"],
    }


def reader():
    a = q.reader()
    if not hasattr(a, "original"):
        a.original = a.request

    def limited(url, params=None, span=None):
        allowance = span[1] - span[0] + 1 if span else 2**25
        if sum(x["bytes"] for x in a.records()) + allowance > 2**29:
            raise RuntimeError("transfer cap")
        return a.original(url, params, span)

    a.request = limited
    return a


def acquire(batch=frames):
    a = reader()
    for key, g in batch().items():
        path = W / (key + ".npy")
        if path.exists():
            continue
        print(key, sum(x["bytes"] for x in a.records()), flush=True)
        z, _t = a.grid(g)
        assert a.digest(z) == g.get("sha256", a.digest(z))
        np.save(path, z)


def outlines():
    import snowrecon_carbon83 as wy
    import snowrecon_id79 as id79

    a = reader()
    for key in ["Shoshone", "Benewah", "Idaho", "Park", "Ruby", "Carbon"]:
        dest = W / (key + ".poly")
        if dest.exists():
            continue
        if key == "Carbon":
            url, field, ids = wy.COUNTY, "pidn", wy.LOTS
        elif key == "Ruby":
            url = "https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer/0"
            field = "APN"
            ids = [RUBY.split("|")[-1]]
        elif key == "Park":
            url, field, ids = (
                q.access.r.idaho.SOURCE["MT"][0],
                "PARCELID",
                data("site93/park")["pair"].split("+"),
            )
        else:
            url, fields = id79.m.source(key)
            field = "PS_PAR_15" if key == "Idaho" else fields.split(",")[0]
            ids = (
                [next(iter(data("id83/areas")))]
                if key == "Idaho"
                else data("discretion-id/evidence")["sites"][key]["lots"]
            )
        polys = []
        for i in ids:
            rows = a.request(
                url + "/query",
                {
                    "where": ("County='Elko' AND " if key == "Ruby" else "")
                    + f"{field}='{i}'",
                    "outFields": field,
                    "f": "geojson",
                    "outSR": 4326,
                    "geometryPrecision": 9,
                },
            )["features"]
            assert rows and all(str(t["properties"][field]) == i for t in rows)
            polys.append(
                sh.geometry.mapping(
                    sh.union_all(
                        [sh.make_valid(sh.geometry.shape(t["geometry"])) for t in rows]
                    )
                )
            )
        save(dest, polys)
        print(key, len(polys), flush=True)


def carbon():
    ref = next(
        v
        for k, v in src("snowrecon_us_interior80/native").items()
        if k in data("discretion-wy/cards") and "+" not in k
    )
    g = ref["grid"]
    x, y, X, Y = g["bounds"]
    wins = []
    for item in ref["tiles"]:
        t = item["native"]["transform"]
        l, r = round(t[2]), round(t[5])
        a, b = max(x, l), min(Y, r)
        w, h = (
            min(X, l + item["native"]["shape"][1]) - a,
            b - max(y, r - item["native"]["shape"][0]),
        )
        if min(w, h) > 0:
            wins.append({"url": item["url"], "window": [a - l, r - b, w, h]})
    return dict(g, windows=wins)


def extra():
    return {"Idaho": data("bitterroot80/run")["grids"]["IDW13"], "Carbon": carbon()}


def more():
    acquire(extra)


def window(key):
    a = reader()
    name = "Carbon" if key.startswith("Carbon") else key
    g = {**frames(), **extra()}[name]
    raw = np.load(W / (name + ".npy"), mmap_mode="r")
    digest = a.digest(raw)
    assert digest == g.get("sha256", digest)
    if key == "Ruby":
        geo = sh.geometry.shape(read(W / "Ruby.poly")[0])
    else:
        parts = read(W / (name + ".poly"))
        geo = sh.union_all(
            [sh.geometry.shape(t) for t in (parts[:1] if key == "Carbon" else parts)]
        )
    assert geo.geom_type == "Polygon"
    fit = q.scan.gate.site_fit(geo)
    assert fit["status"] == "qualified"
    sw = prev.pinned()
    dest = W / (digest + ".npy")
    if not dest.exists():
        dest.symlink_to(W / (name + ".npy"))
    with patch.object(q, "frame", return_value=dict(g, sha256=digest)):
        win = q.window(0, geo, sw)
    assert win is not None
    return sw, win, geo, fit, digest


def replay(key):
    sw, win, geo, fit, digest = window(key)
    z, tr = win[:2]
    sweep = prev.sweep(sw, key, geo, fit, {}, z, tr)
    t = q.mt.terrain(win, sweep)
    pick = sweep["best"] or sweep["longest"]
    t.update(start_m=pick["start_m"], above_floor_m=pick["start_m"] - fit["floor_m"])
    routes = q.paths(win, sweep)
    print(key, t, flush=True)
    save(
        W / (key + ".result"),
        {
            "terrain": t,
            "fit": fit,
            "grid": digest,
            "native": sweep["sha256"],
            "endpoints": sweep["endpoints"],
            "above_within": sweep["above_within"],
            "clear": routes["clear"],
            "exposure": routes["exposure"],
        },
    )


ORDER = ["Shoshone", "Benewah", "Idaho", "Park", "Ruby", "Carbon", "CarbonPair"]


def measure():
    for key in ORDER:
        if not (W / (key + ".result")).exists():
            replay(key)


def controls():
    from rasterio.transform import rowcol

    prev.cal.W = W / "cal"
    prev.cal.init()
    z, t = prev.cal.sg.grid()
    sg = data("sweetgrass/sweetgrass")["rows"]["base-north-west"]
    project = prev.m.f.n.w.projector(sg["lon"])[0]
    ends = sg["return_line"]["polyline"]
    heights = [float(z[rowcol(t, *project(*i))]) for i in [ends[0], ends[-1]]]
    assert max(heights) - min(heights) == sg["return_m"]
    assert reader().digest(z.astype(float)) == data("idwa110/controls")["sg"]["sha256"]
    save(W / "sg", max(heights))


def verify():
    # Check source alignment and first-valid mosaic identity, including overlaps.
    a = reader()
    for name, g in {**frames(), **extra()}.items():
        raw = np.load(W / (name + ".npy"), mmap_mode="r")
        left, _, _, top = g["bounds"]
        seen = np.zeros(raw.shape, bool)
        for v in g["windows"]:
            if not v.get("window") or v.get("cells") == 0:
                continue
            with a.rio.open(W / v["url"].split("/")[-1]) as ds:
                assert ds.res == (1, 1) and ds.crs.to_epsg() in (
                    g["epsg"],
                    g["epsg"] - 5700,
                )
                assert (
                    abs(ds.transform.c - round(ds.transform.c)) < 0.001
                    and abs(ds.transform.f - round(ds.transform.f)) < 0.001
                )
                x, y, w, h = v["window"]
                i = top - round(ds.transform.f) + y
                j = round(ds.transform.c) - left + x
                u, b = max(0, -i), min(h, raw.shape[0] - i)
                l, r = max(0, -j), min(w, raw.shape[1] - j)
                part = ds.read(
                    1,
                    window=a.rio.windows.Window(x + l, y + u, r - l, b - u),
                    masked=True,
                ).filled(np.nan)
                sel = np.s_[i + u : i + b, j + l : j + r]
                valid = np.isfinite(part) & ~seen[sel]
                assert np.array_equal(raw[sel][valid], part[valid]), name
                seen[sel] |= valid
        assert np.array_equal(seen, np.isfinite(raw))
        save(
            W / (name + ".verified"),
            {"valid": int(seen.sum()), "different": 0, "sha256": a.digest(raw)},
        )
        print(name, seen.sum(), flush=True)


def failures():
    from snowrecon_ravalli_eval113 import decision

    for key in ("Park", "Ruby"):
        sw, win, geo, fit, digest = window(key)
        raw, tr, job, p, _ = win
        z, t = q.mt.loop.smaller(raw, tr)
        mask = q.geometry_mask([p], z.shape, t, invert=True)
        angle = sw.base_angle(z)
        ground = q.scan.gate.us.above_floor((z, mask, angle, 9), fit)
        r = read(W / (key + ".result"))
        v = r["terrain"]
        assert v["vertical_m"] == ground["vert_above_floor_m"]
        if key == "Park":
            d = data("site93/park")
            layers = [
                x["sources"]
                for x in d["ledger"].values()
                if x["pid"] in d["pair"].split("+")
            ]
            assert len(layers) == 2
        else:
            layers = [src("nv91/review")["lots"][RUBY]["boundaries"]]
        row = dict(
            **ground,
            drop=v["relief_m"],
            road_m=v["road_m"],
            steep_sustained=v["sustained_m"] >= q.mt.rt.terrain.SUSTAINED_M,
            transport=v["peak_reachable"],
            return_15_25_m=v["return_m"],
            models={"private_tracked": {"days_without_refill": v["days"]}},
        )
        label = decision(
            row,
            fit,
            layers,
            read(W / (key + ".verified"))["sha256"] == digest,
            r["clear"]["cat"],
            r["clear"]["descent"],
            v["start_m"],
        )
        assert label == "start_below_floor"
        # Secondary check on the same #689 endpoint population. No new layout.
        a, b, _, grade = sw.rt.links(z, mask, p, t)
        band = (angle >= 15) & (angle <= 25)
        ok = band.flat[a] & band.flat[b] & (abs(grade) >= 15) & (abs(grade) <= 25)
        high = np.where(grade[ok] > 0, b[ok], a[ok])
        low = np.where(grade[ok] > 0, a[ok], b[ok])
        start, _ = sw.highest(z, high, low)
        ends = np.unique(low)
        assert len(ends) == r["endpoints"]
        drops = z.flat[start[ends]] - z.flat[ends]
        eligible = z.flat[start[ends]] >= fit["floor_m"]
        roads = prev.m.f.n.roads(geo, job["lon"])
        idx, dist = sh.STRtree(sh.get_parts(roads)).query_nearest(
            sh.points(sw.rt.coords(t, ends, z.shape)),
            all_matches=False,
            return_distance=True,
        )
        assert np.array_equal(idx[0], np.arange(len(ends)))

        def pick(ok, drops=drops, z=z, start=start, ends=ends, dist=dist):
            if not ok.any():
                return None
            j = np.flatnonzero(ok)[np.argmax(drops[ok])]
            return {
                "return_m": float(drops[j]),
                "start_m": float(z.flat[start[ends[j]]]),
                "road_m": float(dist[j]),
            }

        save(
            W / (key + ".failure"),
            {
                "label": label,
                "margin_m": v["above_floor_m"],
                "above_floor": pick(eligible),
                "above_in_reach": pick(eligible & (dist <= 1000)),
            },
        )


def metrics(drop, road, vertical, days, cat, down, area):
    return {
        "return_m": drop,
        "road_m": road,
        "vertical_m": vertical,
        "days": days,
        "cat_clear": cat,
        "descent_clear": down,
        "exposure_m2": area,
    }


def from_measurement(m, drop, road):
    return metrics(
        drop,
        road,
        m["vertical_m"],
        m["days"],
        m["routes"]["cat"]["clear"],
        m["routes"]["return"]["clear"],
        m["exposure"]["avalanche_exposure"]["area_m2"],
    )


def western(v, drop, road):
    l = v["lidar"]
    t = l["inputs"]
    return metrics(
        drop,
        road,
        t["vert_above_floor_m"],
        t["models"]["private_tracked"]["days_without_refill"],
        l["safe"]["cat"],
        l["safe"]["return"],
        l["exposure"]["avalanche_exposure"]["area_m2"],
    )


def old(key):
    if key in ("Shoshone", "Benewah"):
        v = data("discretion-id/evidence")["sites"][key]
        m = data("id79/review")["rows"][v["key"]]
        flags = data("id79/lots")
        return (
            "discretion-id/evidence + id79/review",
            metrics(
                v["return_m"],
                v["base_road_m"],
                v["vertical_m"],
                m["days"],
                v["cat_clear"],
                v["return_line_clear"],
                v["exposure"]["area_m2"],
            ),
            v["travel"],
            [(flags[i]["built"], flags[i]["high_value"]) for i in v["lots"]],
            v["fit"],
        )
    if key == "Park":
        p = data("site93/park")
        v = p["layouts"][p["pair"]]
        m = v["measurement"]
        return (
            "site93/park + sweep100/park",
            metrics(
                m["return_m"],
                m["base_road_m"],
                m["vertical_m"],
                m["days"],
                v["cat_clear"],
                v["return_line_clear"],
                v["exposure"]["area_m2"],
            ),
            v["travel"],
            [(i["built"], i["high_value"]) for i in v["flags"].values()],
            v["fit"],
        )
    if key == "Idaho":
        v = next(x for x in data("id83/report").values() if x["county"] == "Idaho")
        m = v["lidar"]
        return (
            "id83/report",
            from_measurement(m, m["return_m"], m["road_m"]),
            v["getting_there_km"],
            [(v["rule10"]["improved"], v["rule10"]["high_value"])],
            m["fit"],
        )
    if key == "Ruby":
        d = src("nv91/review")
        k = RUBY
        v = d["options"][k]
        t = v["lidar"]["inputs"]
        f = d["lots"][k]["flags"]
        return (
            "data/nv91/review",
            western(v, t["return_15_25_m"], t["road_m"]),
            v["travel"],
            [(f["built"], f["high_assessed"])],
            v["fit"],
        )
    assert key in ("Carbon", "CarbonPair")
    v = list(data("discretion-wy/cards").values())[int(key == "CarbonPair")]
    t = v["terrain"]
    flags = src("snowrecon_us_carbon83/carbon")["lots"]
    return (
        "discretion-wy/cards + data/snowrecon_us_interior80/native",
        metrics(
            t["return_m"],
            t["road_m"],
            t["vertical_m"],
            t["days"],
            v["clear"]["cat"],
            v["clear"]["return"],
            v["exposure_m2"],
        ),
        v["getting_there_km"],
        [
            (flags[i]["positive_improvements"], flags[i]["high_value"])
            for i in v["lots"]
        ],
        v["fit"],
    )


def row(
    key, status, source, method, digest, fit, start, values, travel, flags, **extra
):
    assert (
        len(travel) == 7 and fit["n"] == len(fit["stations"]) >= 6 and fit["r2"] >= 0.4
    )
    methods = {
        "return_m": "#689 distinct downhill endpoints",
        "road_m": "Endpoint to mapped road (#689)",
        "vertical_m": "Own R0 on aligned 3 m cells",
        "days": "Reachable private tracked capacity",
        "cat_clear": "Sustained steep cells along ascent",
        "descent_clear": "Sustained steep cells along descent",
        "exposure_m2": "1 m D8 source cells above return",
    }
    if key == "Sweet Grass":
        methods["road_m"] = "Original mapped gap · no new endpoint claim"
        methods["return_m"] = "Benchmark route, reproduced on cached 3 m analysis"
        methods["days"] = "Original benchmark capacity"
    if key in ("Cache", "Summit"):
        for field in (
            "vertical_m",
            "days",
            "cat_clear",
            "descent_clear",
            "exposure_m2",
        ):
            methods[field] = "Earlier package · " + methods[field]
    return dict(
        measurement=methods,
        site=key,
        status=status,
        source=source,
        method=method,
        sha256=digest,
        fit=fit,
        start_m=start,
        margin_m=start - fit["floor_m"],
        at_floor=start >= fit["floor_m"],
        figures=values,
        travel=travel,
        flags=[{"built": b, "high_value": h} for b, h in flags],
        **extra,
    )


def eligible(status, start, floor):
    return (
        status != "ownership_unverified"
        and floor is not None
        and start is not None
        and start >= floor
    )


def rerun(key):
    path, before, travel, flags, original = old(key)
    r = read(W / (key + ".result"))
    t = r["terrain"]
    values = metrics(
        t["return_m"],
        t["road_m"],
        t["vertical_m"],
        t["days"],
        r["clear"]["cat"],
        r["clear"]["descent"],
        r["exposure"]["area_m2"],
    )
    delta = {
        k: values[k] - v
        if not isinstance(v, bool)
        else ("unchanged" if v == values[k] else "changed")
        for k, v in before.items()
    }
    status = {
        "Idaho": "discretion_final · operating land review",
        "Carbon": "easement terms unresolved",
        "CarbonPair": "easement terms unresolved",
    }.get(key, "discretion_final")
    alt = read(W / (key + ".failure")) if key in ("Ruby", "Park") else None
    if alt:
        assert (
            alt["margin_m"] == t["above_floor_m"] < 0 and alt["above_in_reach"] is None
        )
        status = ("ownership_unverified · " if key == "Ruby" else "") + alt["label"]
    elif status.startswith("discretion_final"):
        assert (
            eligible(status, t["start_m"], r["fit"]["floor_m"])
            and 0 < 150 - t["return_m"] <= 5
        )
    proof = read(W / (("Carbon" if key.startswith("Carbon") else key) + ".verified"))
    assert proof["sha256"] == r["grid"]
    return row(
        key,
        status,
        path,
        "#689 replay",
        r["native"],
        r["fit"],
        t["start_m"],
        values,
        travel,
        flags,
        previous=before,
        previous_fit=original,
        previous_method="Earlier USGS 1 m to 3 m analysis",
        road_basis="endpoint"
        if key in ("Shoshone", "Benewah", "Park")
        else "footprint",
        delta=delta,
        identity=proof,
        stops=r["endpoints"],
        above_within=r["above_within"],
        check=alt,
        steep_pct=t["steep_pct"],
        sustained_m=t["sustained_m"],
    )


def existing():
    d = data("report-ready/mt96/loop")
    k = "+".join(d["lots"])
    t = data("reach109/capacity")[k]
    f = data("report-ready/mt96/record")
    b = d["best"]
    yield row(
        "MT96",
        "steep review · legal passage unknown",
        "report-ready/mt96/loop + reach109/capacity + reach109/exposure",
        "#689",
        d["sha256"],
        d["fit"],
        b["start_m"],
        metrics(
            b["drop_m"],
            b["road_m"],
            t["vertical_m"],
            t["days"],
            t["clear"],
            t["clear"],
            data("reach109/exposure")["results"]["short"]["count"],
        ),
        d["travel"],
        [(f[i]["built"], f[i]["high_value"]) for i in d["lots"]],
        steep_pct=t["steep_pct"],
        sustained_m=t["longest_m"],
    )
    s = data("gate74/calibration")
    v = data("sweetgrass-rule10/review")["layouts"]["MT-4794AFC2C63919B1"]
    t = v["terrain"]
    hits = s["lidar"]["hits"]
    yield row(
        "Sweet Grass",
        "frozen · steep review",
        "gate74/calibration + idwa110/controls + site87/sites + sweetgrass-rule10/review",
        "Earlier 3 m analysis from 1 m · #689 return control only",
        data("idwa110/controls")["sg"]["sha256"],
        s["corridor"]["fit"],
        read(W / "sg"),
        metrics(
            t["return_m"],
            t["road_m"],
            t["vertical_m"],
            t["days"],
            hits["cat"] == 0,
            hits["return_line"] == 0,
            data("site87/sites")["layouts"]["base-north-west"]["exposure"]["area_m2"],
        ),
        v["travel"]["km"],
        [(None, None)] * 3,
        steep_pct=t["over35_pct"],
        sustained_m=t["steep_max_run_m"],
    )
    for county, d in data("idwa111/blocks").items():
        for label, v in d["cases"].items():
            f = d["ledger"]["flags"]
            yield archived(
                county + " " + label,
                v,
                [(f[i]["improved"], f[i]["high_value"]) for i in label.split("+")],
                "idwa111/blocks + idwa111/audit",
            )
    v = next(v for k, v in data("idwa110/stops").items() if "King" in k)
    yield archived(
        "King",
        v,
        [(i["improved"], i["high_value"]) for i in v["records"].values()],
        "idwa110/stops + idwa110/sources",
    )
    for county, folder in [("Cache", "ut94"), ("Summit", "ut100")]:
        k = next(
            i
            for i, v in src("ut110/stops").items()
            if i.startswith("UT|" + county + "|") and v["endpoints"] in (144521, 188031)
        )
        d = src(folder + "/review")
        v = d["options"][k]
        stop = src("ut110/stops")[k]
        b = stop["best"]
        flags = []
        for i in v["parts"]:
            if county == "Cache":
                f = d["flags"]["checks"][i]["flags"]
                flags.append((f["built"], f["high"]))
            else:
                f = d["lots"][i]["flags"]
                flags.append((f["building"], f["high_assessed_value"]))
        yield row(
            county,
            "frozen · read only",
            "data/ut110/stops + data/" + folder + "/review",
            "#689 stops · earlier route and terrain",
            stop["sha256"],
            v["fit"],
            b["start_m"],
            western(v, b["return_m"], b["road_m"]),
            v["travel"],
            flags,
            steep_pct=v["lidar"]["steep_pct"],
            sustained_m=v["lidar"]["longest_m"],
        )


def archived(name, v, flags, path):
    s = v["sweep"]
    b = s["longest"]
    m = v["measurement"]
    assert b["drop_m"] == m["return_m"]
    return row(
        name,
        "below target" if name != "King" else "below target · recorded class unknown",
        path,
        "#689 stops · companion native terrain",
        s["sha256"],
        s["fit"],
        b["start_m"],
        from_measurement(m, b["drop_m"], b["road_m"]),
        s["travel"],
        flags,
        steep_pct=m["steep_pct"],
        sustained_m=m["steep_max_run_m"],
    )


def publish():
    D.mkdir(exist_ok=True)
    rows = [rerun(k) for k in ORDER] + list(existing())
    save(D / "ledger.json", rows)
    save(
        D / "changes.json",
        [
            {
                "site": r["site"],
                "old": r["previous"],
                "new": r["figures"],
                "delta": r["delta"],
                "road_basis": r["road_basis"],
                "floor_delta_m": r["fit"]["floor_m"] - r["previous_fit"]["floor_m"],
                "check": r["check"],
            }
            for r in rows
            if "delta" in r
        ],
    )
    logs = reader().records()
    total = sum(x["bytes"] for x in logs)
    minimum = min(x["before"] for x in logs)
    assert total <= 2**29 and minimum >= 6 * 2**30
    save(
        D / "audit.json",
        {
            "bytes": total,
            "minimum_free": minimum,
            "requests": len(logs),
            "pin": prev.PIN,
            "replays": ORDER,
            "rank4": data("residual114/review")["features"]["runs"]["inside_m"],
        },
    )


if __name__ == "__main__":
    W.mkdir(exist_ok=True)
    for step in sys.argv[1:]:
        globals()[step]()
