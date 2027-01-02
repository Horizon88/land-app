"""Controls and unrounded, independently replayed lift witnesses."""

from snowrecon_b71_r22_measure import *
import json, subprocess, re
from snowrecon_b71_r7_measure import profile


def control(c):
    roads(c)
    _, h = min((x["trial"]["distance"], h) for h, x in c["shapes"].items() if "trial" in x)
    p = pickle.loads((U / "parts").read_bytes())[h]
    assert sha(p.wkb) == h
    pts = v.m.free.lift.lattice(p.buffer(-10))
    ref = c["shapes"][h]["trial"]["point"]
    assert min(sh.distance(sh.points(pts), v.local(sh.Point(ref)))) < 1e-6
    proof = n.road.nearest(tuple(ref))
    assert proof["exact"] and proof["m"] == 473.78633930745355
    keys = [u for u in v.tilekeys(v.geo(p)) if u in c["pins"]]
    assert all(hashfile(locate20(u)) == c["pins"][u] for u in keys)
    site = v.geo(p)
    fit.grid, fit.tf, _ = v.r3.masked(site, *v.source(site, keys)[:2], 3)
    _, r = fit.test((h, p))
    assert r["point"] == ref and r["reason"] == "cross"
    return dict(shape=h, proof=proof, keys=keys, margin=r["margin"])


def replay(k, g, h, r):
    p = shape22(k, g)
    assert run((k, g, h))[1] == r

    def height(pts):
        x, y = (~fit.tf) * (pts[..., 0], pts[..., 1])
        return fit.map_coordinates(fit.grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    pairs = []
    v.m.free.lift._search(p, height, pairs=pairs)
    for _, a, b, why in pairs:
        if why != r["reason"]:
            continue
        point = sh.Point(a)
        d = point.distance(fit.tree.geometries[fit.tree.nearest(point)])
        if d > 1000:
            continue
        line = v.geo(sh.LineString([a, b]))
        m = profile(dict(id=h, geometry=mapping(line)), p, fit.grid, fit.tf, 32654)
        if "cross_deg" not in m:
            continue
        gap = m["cross_deg"] - 8 if why == "cross" else max(-m["min_deg"], m["max_deg"] - 30)
        if abs(gap - r["margin"]) > 1e-6:
            continue
        pt = list(line.coords[0])
        proof = n.road.nearest(tuple(pt))
        return dict(
            shape=h,
            k=k,
            group=g,
            reason=why,
            margin=r["margin"],
            attempt=m,
            road=proof,
            known=d,
            snow=snow(pt, m["base_m"], False),
        )
    raise ValueError((h, r))


def report():
    setup20()
    c = read(Path(P22 + "_census.json"))
    old = read("docs/snowrecon_b71_r21.json")
    ctrl = control(old["corridor"])
    print("control", ctrl["proof"]["m"], flush=True)
    out = {}
    jobs = {}
    pins = {}
    for k, t in c["towns"].items():
        if not t["sets"]:
            continue
        rows = read(D22 / ("results" + k))
        for g, h in t["sets"]:
            if h not in c["prior"]:
                jobs[h] = (k, g)
                out[h] = rows[h]
    for u in sorted({u for r in out.values() for u in r.get("keys", [])}):
        pins[u] = hashfile(locate20(u)) if locate20(u).is_file() else None
    front = []
    pool = facilities()
    ranked = sorted(
        (r["margin"] / (8 if r["reason"] == "cross" else 30), h)
        for h, r in out.items()
        if r["reason"] in ("cross", "pitch") and not r["voidPixels"]
    )
    for score, h in ranked[:20]:
        k, g = jobs[h]
        roads(c["towns"][k])
        t = replay(k, g, h, out[h])
        t.update(relative=score, travel=travel(t["snow"]["point"], pool))
        print(h[:8], t["reason"], t["margin"], t["road"]["exact"], flush=True)
        front.append(t)
    assert len(front) == 20
    fits = read(D22 / "returns")
    shrink = read(D22 / "shrink")
    pair = read(D22 / "pair")
    context = read(D22 / "neighbours")
    for h, r in out.items():
        reason = r["reason"]
        if reason == "fit":
            vote = fits[h]["votes"][0]
            assert not vote["road"]["exact"]
            r["outcome"] = (
                "unknown nearest road"
                if vote["status"] == "road pending"
                else "unknown coverage after return miss"
            )
            r["upper"] = next(
                x["upper"] for x in pair if math.dist(x["line"][0], vote["base"]["point"]) < 1e-10
            )
            continue
        if reason == "gain" and r["margin"] <= 5:
            r["outcome"] = "unknown gain profile"
            continue
        if reason == "clearance":
            r["margin"] = 10 - r["actual"]
        r["outcome"] = (
            "unknown coverage"
            if r.get("voidPixels") or reason in ("profile void", "unknown DEM1A")
            else (
                "unknown start"
                if reason in ("no valid corridor start", "no pair", "empty lattice")
                else "bound" if reason in ("inset span", "native relief ceiling") else "lift miss"
            )
        )
    remote = "0c31afb7a2ae84320863b545f1b17644a6f9b5d0"
    raw = subprocess.check_output(["git", "show", remote + ":docs/snowrecon_r173_census.json"])
    local = (
        set(context["plots"])
        | set(out)
        | set(c["prior"])
        | {x["hash"] for t in c["towns"].values() for x in t["lots"].values()}
    )
    for h, d in old["sites"].items():
        local.update([h, *d["lots"], *d["neighbours"]])
    assert not local.intersection(re.findall("[a-f0-9]{64}", raw.decode()))
    scope = dict(commit=remote, sha256=sha(raw), intersection=0, compared=len(local))
    print(Counter(r["outcome"] for r in out.values()))
    write(
        Path(P22 + ".json"),
        dict(
            detail=read(D22 / "detail"),
            scope=scope,
            newSites={pair[0]["id"]: dict(id=pair[0]["id"], town="15225", lift=pair[0])},
            context=context,
            fits=fits,
            shrink=shrink,
            pair=pair,
            sites=old["sites"],
            approach=old["approach"],
            control=ctrl,
            frontier=front,
            results=out,
            dem=pins,
            snowPin=hashfile(T / "snow"),
            sources=read(D22 / "photos"),
            counts=Counter(r["outcome"] for r in out.values()),
        ),
    )


if __name__ == "__main__":
    report()
