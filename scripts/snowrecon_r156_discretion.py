"""Evaluate the whole diagnostic even when the first vertical gate misses."""

from snowrecon_r156_growth import *
import snowrecon_tbar as bar


def surface(g):
    return source(g, keys(g))


def sampler(g, src):
    grid, tf, _ = r3.masked(g, *src[:2], 3)

    def height(xy):
        x, y = (~tf) * (xy[..., 0], xy[..., 1])
        return bar.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    return height


def profile(poly, height, xy):
    q = bar.diagnose_line(poly, height, None, False, (None, xy))
    if "profile" not in q:
        return dict(unknown=True)
    length = q["length"]
    z = np.array(q["profile"])
    pitch = np.degrees(np.arctan(np.diff(z) * ((len(z) - 1) / length)))
    cross = np.degrees(np.arctan(np.abs(np.diff(q["sides"], axis=0)) / 20))
    line = sh.LineString(xy)
    return dict(
        length=length,
        gain=float(z[-1] - z[0]),
        average=math.degrees(math.atan2(z[-1] - z[0], length)),
        clearance=poly.boundary.distance(line),
        inside=poly.buffer(-10).covers(line),
        pitchMin=float(pitch.min()),
        pitchMax=float(pitch.max()),
        cross=float(cross.max()),
        line=sh.get_coordinates(geo(line)).tolist(),
        base=q["profile"][0],
        profile=q["profile"],
        sides=q["sides"],
        first=q["reason"],
    )


def other_failures(p):
    return {
        k: v
        for k, v in dict(
            short=300 - p["length"],
            long=p["length"] - 1200,
            average=max(8 - p["average"], p["average"] - 27),
            clearance=(
                10 - p["clearance"]
                if not p["inside"] or p["clearance"] < 10 - 1e-7
                else 0
            ),
            pitch=max(-p["pitchMin"], p["pitchMax"] - 30),
            cross=p["cross"] - 8,
            median=150 - p["median"],
            p25=135 - p["p25"],
            votes=12 - p["votes"],
            snow=p["snow"]["required"] - p["snow"]["mesh"]["G02-12"],
            road=p["road"]["lower"] - 1000,
        ).items()
        if v > 0
    }


def examine(data):
    out = {}
    for k, x in sorted(data["sets"].items(), key=lambda pair: pair[1]["margin"]):
        if x["gate"] != "gain" or x["margin"] > 5:
            continue
        g = sh.union_all([gs[i] for i in x["lots"]])
        assert few.c.digest(g) == k and not x["voidPixels"]
        src = surface(g)
        poly = local(g)
        height = sampler(g, src)
        _, diag = bar.search(
            poly, height, np.array(local(g.centroid).coords[0]), diagnose="pairs"
        )
        p = profile(poly, height, np.array(diag["xy"]))
        assert abs(x["actual"] - p["gain"]) < 1e-8, (k, x["actual"], p)
        base = p["line"][0]
        station = m.belt.station_measurer(g, src)(base)
        p.update(
            median=station["median"],
            p25=station["p25"],
            votes=m.free.s.crb_station_votes(station),
            drops=station["estimates"],
            grade=m.grade(station["reference"]),
            track=station["reference"]["path"],
            road=rep.road(base, data["pins"], False),
            snow=m.snow(
                base, p["base"], "Shiribeshi", depths([opp.snow.mesh_code(*base[::-1])])
            ),
            voids=attempt_void(p["line"], keys(g)),
        )
        assert p["road"]["exact"]
        p["failures"] = other_failures(p)
        x["status"] = "fail" if p["failures"] else "discretion case"
        out[k] = p
        print(k[:10], p["failures"], flush=True)
    assert len(out) == 83
    data["discretion"] = out
    return data


if __name__ == "__main__":
    dump(T / "audit83", examine(read(inp.R156)))
