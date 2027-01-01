"""Reconcile both surveys without turning an incomplete search into a rejection."""

from snowrecon_r153_native import *
import ast, subprocess, sys


def control():
    raw = subprocess.check_output(
        [
            sys.executable,
            "-c",
            "from snowrecon_honshu_reopen import replay; replay('tsukioka')",
        ],
        text=True,
    )
    name, count, values = raw.strip().splitlines()[-1].split(" ", 2)
    assert name == "tsukioka" and count == "32"
    return dict(tiles=int(count), **ast.literal_eval(values))


def status(z):
    f = z["fit"]
    q = f.get("pending") or f.get("reason")
    z.update(
        status="unresolved" if f.get("pending") or f.get("capped") else "fail",
        reason=q,
        margin=f.get("margin"),
        limit=f.get("limit"),
    )
    if f.get("reason") == "cross":
        z["limit"] = 8
    if f.get("reason") == "land":
        z["limit"] = 300 if f.get("constraint") == "short" else 10
    if f.get("reason") == "pitch":
        a = f["attempt"]
        z["limit"] = 0 if -a["min_deg"] >= a["max_deg"] - 30 else 30
    if z.get("traces"):
        v = z["traces"]
        t = min(v, key=rep.normalized)
        z.update(index=t["index"], limit=150, margin=150 - t["median"], reason="return")
        if any(x["status"].startswith("unresolved") for x in v):
            z.update(status="unresolved", reason="unresolved (void on route)")
        if any(x["status"] in ("snow", "road pending") for x in v):
            raise ValueError("cover replay required")
    return z


def rank(z):
    if z.get("traces"):
        return rep.normalized(z["traces"][z["index"]])
    if z.get("margin") is None:
        return None
    return z["margin"] / (z["limit"] or 30)


def build(online=False):
    c = read(CENSUS153)
    h = read(T / "r4_census")
    reserved = lane6()
    hok_hashes = {h["ids"][j] for i in S["pending"] for j in h["groups"][int(i)]}
    assert not reserved.intersection(hok_hashes | set(c["ids"]))
    gs = load("hok")
    ng = load("north")
    results = {}
    cards = []
    misses = []
    manifest = {}
    for island, ids in [("H", S["pending"]), ("T", c["queue"])]:
        for i in ids:
            k = island + i
            source = h if island == "H" else c
            row = source["rows"][i]
            if island == "H":
                v = read(T / ("audit" + i))
                z = dict(v, fit=prior["results"][i]["fit"])
                if v["reason"] == "return":
                    z["traces"] = v["samples"]
                    z["index"] = min(v["samples"], key=rep.normalized)["index"]
                g = gs[i]
                towns = [h["towns"][code]["town"] for code in row["towns"]]
            else:
                g = ng[i]
                towns = [c["towns"][code]["name"] for code in row["towns"]]
                f = T / ("trial" + i)
                if not f.exists():
                    results[k] = dict(
                        status="unmeasured", reason="DEM budget", towns=towns
                    )
                    continue
                z = status(read(f))
                z["keys"] = row["keys"]
                z["empty"] = [j for j in row["keys"] if not path(j).stat().st_size]
                if z.get("diagnostic"):
                    z["samples"] = [attempt_void(z["diagnostic"]["line"], row["keys"])]
                    if any(
                        z["samples"][0][j]
                        for j in ("baseVoid", "lineVoid", "corridorVoid")
                    ):
                        z.update(
                            status="unresolved", reason="unresolved (void on route)"
                        )
                    z.update(
                        line=z["diagnostic"]["line"], base_m=z["diagnostic"]["base_m"]
                    )
            for key in row["keys"]:
                manifest[key] = digest(path(key))
            results[k] = z
            z.update(towns=towns, view=row["view"])
            pt = None
            if z.get("traces"):
                t = z["traces"][z["index"]]
                pt = t["base"]["point"]
                if t["reference"]:
                    cards.append(
                        dict(
                            id=r.gid(g),
                            block=k,
                            point=pt,
                            geometry=sh.geometry.mapping(g),
                            line=z["fit"]["lines"][t["index"]]["line"],
                            track=t["reference"],
                            median=t["median"],
                            p25=t["p25"],
                            votes=t["votes"],
                            count=len(source["groups"][int(i)]),
                            town=" / ".join(towns),
                        )
                    )
            elif z.get("line"):
                pt = z["line"][0]
            if rank(z) is not None:
                if pt is None:
                    pt = list(g.representative_point().coords[0])
                misses.append(
                    dict(
                        id=k,
                        block=k,
                        town=towns,
                        normalized=rank(z),
                        margin=z["margin"],
                        limit=z["limit"],
                        reason=z["fit"].get("reason", z["reason"]),
                        outcome=z["status"],
                        view=z["view"],
                        point=pt,
                        origin=(
                            "lift"
                            if z.get("traces") or "line" in z
                            else "interior reference only"
                        ),
                    )
                )
    picks = sorted(misses, key=lambda x: (x["normalized"], x["block"]))[:20]
    for x in picks:
        z = results[x["block"]]
        p = x["point"]
        if z.get("traces"):
            snow = z["traces"][z["index"]]["base"]
        elif x["block"][0] == "T":
            snow = live(p, z.get("base_m"))
        else:
            snow = m.snow(
                p,
                z.get("base_m"),
                "Kamikawa" if p[0] > 141.6 else "Shiribeshi",
                depths([opp.snow.mesh_code(*p[::-1])]),
            )
        x["snow"] = snow
    replayed = []
    for x in picks[:10]:
        k = x["block"]
        i = k[1:]
        original = prior["results"][i] if k.startswith("H") else results[k]
        test = measure(
            (gs if k.startswith("H") else ng)[i],
            (h if k.startswith("H") else c)["rows"][i]["keys"],
        )
        for name in ("fit", "trials"):
            assert json.loads(json.dumps(test[name])) == original[name], (k, name)
        replayed.append(k)
    if online:
        # Give every frontier reference a local search before extending to 6 km.
        keys = m.road_keys
        with patch.object(m, "road_keys", lambda p, _: keys(p, 650)):
            for x in cards + picks:
                rep.road(x["point"], manifest, True)
    for x in cards + picks:
        x["road"] = rep.road(x["point"], manifest, online)
        if "track" in x:
            results[x["block"]]["traces"][results[x["block"]]["index"]]["road"] = x[
                "road"
            ]
        print(x["block"], x["road"]["lower"], flush=True)
    travel(cards + picks, [])
    missing = Counter(
        h["towns"][x["towns"][0]]["town"]
        for x in prior["results"].values()
        if x["reason"] == "no verified archive"
    )
    # Include the exploratory 650 m windows even if a closer road was proven.
    for file in sorted(DEST.iterdir()):
        key = file.name.removesuffix(".png").replace("-", "/")
        assert manifest.setdefault(key, digest(file)) == digest(file)
    d = dict(
        replayed=replayed,
        results=results,
        tsukioka=control(),
        reserved=sorted(reserved),
        hokHashes=sorted(hok_hashes),
        summary=Counter(x["status"] for x in results.values()),
        frontier=picks,
        cards=cards,
        pins=manifest,
        archiveGaps=missing,
        controls=read(T / "controls"),
        bounds=read(T / "bounds"),
        new=sorted(f.name for f in DEST.iterdir()),
    )
    dump(T / "final", d)
    dump(inp.R153, inp.stamped(inp.R153, d))


if __name__ == "__main__":
    build("--online" in __import__("sys").argv)
