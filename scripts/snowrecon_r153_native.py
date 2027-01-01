"""Reconstruct diagnostic pairs, measure on the exact footprint and replay finalists."""

from snowrecon_r153_census import *
from snowrecon_r151_report import travel


def diagnostic(g, keys, fit):
    if fit.get("attempt"):
        return fit["attempt"]
    if fit.get("reason") not in ("gain", "length", "average"):
        return
    captured = []
    search = m.free.lift.search

    def capture(*args, **kwargs):
        value = search(*args, **kwargs)
        if "xy" in value[1]:
            xy = np.array(value[1]["xy"])
            captured.append(
                dict(
                    line=sh.get_coordinates(geo(sh.LineString(xy))).tolist(),
                    base_m=float(args[1](xy)[0]),
                )
            )
        return value

    with patch.object(m.free.lift, "search", capture):
        assert native.fit_block(g, keys) == fit
    return captured[-1]


def supplement():
    gs = load("hok")
    for i in S["pending"]:
        z = read(T / ("audit" + i))
        f = prior["results"][i]["fit"]
        t = diagnostic(gs[i], z["keys"], f)
        if t:
            z.update(line=t["line"], diagnostic=f["reason"], base_m=t.get("base_m"))
            if not z["samples"]:
                v = attempt_void(t["line"], z["keys"])
                z["samples"] = [v]
                if any(v[k] for k in ("lineVoid", "baseVoid", "corridorVoid")):
                    z["reason"] = "unresolved (void on route)"
            dump(T / ("audit" + i), z)
            print(i, z["diagnostic"], flush=True)


def live(pt, z, *unused):
    k = hs.climate.mesh_code(*pt[::-1])
    table = read(C / "cells.json")
    cm = next((x[k][0] for x in table.values() if k in x), None)
    return dict(
        code=k,
        point=pt,
        z=z,
        mesh={"G02-22": cm},
        live=hs.climate.verdict(cm, FLOOR["threshold"], FLOOR["se"]),
        required=FLOOR["threshold"] + FLOOR["se"],
    )


def honshu():
    return (
        patch.object(m, "snow", live),
        patch.object(
            old, "snow_values", __import__("functools").lru_cache()(lambda: None)
        ),
        patch.object(old, "label", lambda v: "G02-22 v2 " + str(v["live"])),
    )


def north():
    c = read(CENSUS153)
    gs = load("north")
    for k in c["queue"]:
        f = T / ("trial" + k)
        if f.exists():
            continue
        belt.guard()
        keys = c["rows"][k]["keys"]
        if not acquire152(keys):
            break
        z = measure(gs[k], keys)
        fit = z["fit"]
        line = diagnostic(gs[k], keys, fit)
        if line:
            z["diagnostic"] = line
        if z["trials"]:
            a, b, h = honshu()
            with a, b, h:
                z["traces"] = vote152(gs[k], keys, fit)
            for t in z["traces"]:
                x = next(q for q in z["trials"] if t["index"] in q["indices"])
                assert abs(x["median"] - t["median"]) < 1e-6
        dump(f, z)
        print(
            k,
            len(keys),
            fit.get("reason"),
            fit.get("pending"),
            [(q["median"], q["status"]) for q in z["trials"][:1]],
            flush=True,
        )
