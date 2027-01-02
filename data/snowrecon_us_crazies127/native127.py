"""Serial #797 meter and #793 native windows."""

from run import *
import snowrecon_native97 as adapter
import snowrecon_mtmeasure111 as mt
import snowrecon_idwa110 as old
import snowrecon_queue113 as routes
from unittest.mock import patch


def chunk(method, url, headers, count, expected):
    assert method == "GET" and count
    response = r.fetch(
        url.split("/")[-1] + ":" + headers["Range"],
        url,
        limit=count,
        headers=headers,
        expected=expected,
    )
    if not response or len(response[1]) != count:
        raise OSError("range unavailable")
    return response


def acquire():
    adapter.chunk = chunk
    e.native()


def measure():
    for n, (tag, g) in enumerate(read(W / "shapes").items()):
        k = f"grid{n}"
        info = W / (k + ".info")
        out = W / (k + ".result")
        if out.exists() or not info.exists() or read(info)["missing"]:
            continue
        geo = sh.geometry.shape(g)
        assert geo.geom_type == "Polygon"
        z, tr, _ = old.grid(W, k)
        job = mt.f.n.row(k, geo)
        _, p, inv = mt.rt.project(job)
        fit = e.gate.site_fit(geo)
        v = read(W / "variants")[tag]
        assert fit["status"] == "qualified" and fit["floor_m"] == v["fit"]["floor_m"]
        with patch.object(old, "W", W):
            sw = old.sweep(
                mt.sweep, "+".join(v["lots"]), geo, fit, read(W / "travel")[tag], z, tr
            )
        win = z, tr, job, p, inv
        terrain = mt.terrain(win, sw)
        print(k, tag, terrain, sw["above_within"], flush=True)
        route = routes.paths(win, sw)
        parts = read(W / "new-kept")
        lengths = {
            i: {
                role: transform(edge.xy, sh.LineString(path["polyline"]))
                .intersection(sh.from_wkb(parts[i]["retained"]))
                .length
                for role, path in route["paths"].items()
                if path
            }
            for i in v["lots"]
        }
        save(out, dict(sweep=sw, terrain=terrain, route=route, track_m=lengths))


if __name__ == "__main__":
    acquire()
    measure()
