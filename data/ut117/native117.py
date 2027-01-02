"""Preserve each anchor when measuring connected additions on the native grid."""

from corners117 import *
from blocks116 import access, travel
import shutil


def priority(v):
    return (-v.get("r_median_m", -1), -v.get("r_p90_m", -1), len(v["lots"]), v["key"])


def shortlist(rows):
    out = []
    for r in rows:
        ranked = sorted([v for v in r["layouts"] if "key" in v], key=priority)
        out.extend(ranked)
    return sorted(out, key=priority)[:15]


def run():
    assert get117("calibration") == load116("calibration")
    table = get117("corners")
    shapes = read(W / "shapes")
    jobs = shortlist(table)
    out = get117("measured") if (D / "measured.json").exists() else {}
    journeys = []
    for v in jobs:
        key = v["key"]
        p = sh.from_wkb(shapes[key])
        g = transform(grid.inv, p)
        journeys.append([key, None, None, sh.geometry.mapping(g)])
        if key in out and not out[key]["status"].startswith(
            ("pending native", "queued")
        ):
            continue
        fit = v["fit"]
        if fit["n"] == 5 or 0.38 <= (fit["r2"] or 0) < 0.4:
            out[key] = dict(status="floor_near_miss")
        elif fit["n"] < 6 or (fit["r2"] or 0) < 0.4:
            out[key] = dict(status="unsupported floor")
        elif int((W / "bytes").read_text()) > 455 * 2**20:
            out[key] = dict(status="queued · byte reserve")
        else:
            try:
                record = {}
                original = b.stops

                def capture(*a, **kw):
                    data = original(*a, **kw)
                    record.update(data)
                    return data

                accepted = []
                rejected = []
                for url in sorted(set(b.products("UT", p))):
                    with rasterio.open(n.mosaic.window(url, 0, 131071)) as ds:
                        if (
                            ds.crs.to_epsg() in (26912, 32612)
                            and ds.res == (1, 1)
                            and all(
                                abs(x - round(x)) < 0.001
                                for x in [ds.transform.c, ds.transform.f]
                            )
                        ):
                            accepted.append(url)
                        else:
                            rejected.append(
                                dict(
                                    url=url,
                                    res=ds.res,
                                    epsg=ds.crs.to_epsg(),
                                    reason="outside exact native grid gate",
                                )
                            )
                with patch.object(b, "products", return_value=accepted), patch.object(
                    b, "stops", side_effect=capture
                ) as calls:
                    result = b.measure(key, p)
                    result["rejected"] = rejected
                    if calls.called:
                        result["stops"] = record
                if "stops" in result:
                    stop = result["stops"]
                    result["status"] = (
                        "Rule 10 unresolved · terrain review"
                        if stop["supported"]
                        else "no supported stop"
                    )
                out[key] = result
            except Exception as ex:
                import traceback

                print(
                    [
                        (f.name, f.lineno)
                        for f in traceback.extract_tb(ex.__traceback__)
                    ],
                    flush=True,
                )
                out[key] = dict(status="pending native · " + type(ex).__name__)
        print(key, out[key]["status"], (W / "bytes").read_text(), flush=True)
        save117("measured", out)
    if journeys:
        data = access.build(
            Path.home() / ".cache/snowrecon/story/access", [("ut117", journeys)]
        )
        save117("distances", {k: travel(data, k) for k, *_ in journeys})


if __name__ == "__main__":

    def offline(*a, **kw):
        raise RuntimeError("missing cached range")

    if "--offline" in sys.argv:
        with patch.object(n.lidar, "get", offline):
            run()
    else:
        with patch.object(edges.requests, "request", guard):
            run()
