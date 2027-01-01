"""Follow every terrain survivor down to single lots before interpreting access."""

from snowrecon_b71_r16_roads import *


def smaller(k, q, pools):
    h = q["shape"]
    d = read(L / ("test" + h))
    # Missing road evidence is unresolved, outside the pass/review replay set.
    replay = None
    rr = [dict(n.road.nearest(pt), index=i) for i, pt in points(d)]
    chosen = min(rr, key=lambda t: t["lower"])
    if chosen["lower"] > 0:
        replay = replay15(dict(q, k=k), d)
    vote = d["votes"][chosen["index"]]
    original = eligible15(k, q)
    result = dict(
        k=k,
        row=q["row"],
        group=original,
        roads=rr,
        lower=chosen["lower"],
        snow=vote["base"],
        median=vote["median"],
        p25=vote["p25"],
        votes=vote["votes"],
        travel=travel(chosen["base"], pools),
        replay=replay,
        smaller=[],
    )
    assert not chosen["exact"], chosen
    for size in range(1, len(original)):
        for sub in combinations(original, size):
            if any(
                set(x["group"]) < set(sub) and x.get("verdict") == "unresolved (road)"
                for x in result["smaller"]
            ):
                result["smaller"].append(
                    dict(group=list(sub), reason="contains smaller terrain survivor, road unresolved")
                )
                continue
            for j, p in enumerate(sh.get_parts(union(k, sub))):
                g = v.geo(p)
                a = v.m.few.c.digest(g)
                t = dict(group=list(sub), piece=j, keys=v.tilekeys(g), shape=a)
                span = math.dist(p.bounds[:2], p.bounds[2:])
                if p.area < 6000 + 100 * math.pi:
                    t.update(reason="area", actual=p.area, limit=6000 + 100 * math.pi)
                elif span < 300:
                    t.update(reason="span", actual=span, limit=300)
                elif not all(locate16(u).exists() for u in t["keys"]):
                    t.update(reason="unresolved (missing keys)")
                else:
                    dest = L / ("sub" + a)
                    if (L / ("test" + a)).exists():
                        dest = L / ("test" + a)
                    if not dest.exists():
                        write(dest, test15(k, t))
                    r = read(dest)
                    t.update(compact(r), verdict=r["verdict"])
                    if r["verdict"] == "road pending":
                        proof = L / ("replay" + a)
                        if not proof.exists():
                            write(proof, replay15(dict(t, k=k), r))
                        votes = [dict(n.road.nearest(pt), index=i) for i, pt in points(r)]
                        chosenSub = min(votes, key=lambda x: x["lower"])
                        voteSub = r["votes"][chosenSub["index"]]
                        t.update(
                            verdict="unresolved (road)",
                            roads=votes,
                            replay=read(proof),
                            travel=travel(chosenSub["base"], pools),
                            median=voteSub["median"],
                            p25=voteSub["p25"],
                            votes=voteSub["votes"],
                            snow=voteSub["base"],
                        )
                        assert all(not x["exact"] for x in t["roads"])
                result["smaller"].append(t)
    write(L / ("detail" + h), result)


if __name__ == "__main__":
    setup16()
    pools = facilities()
    wanted = {
        p.name[4:]
        for p in L.glob("test" + "?" * 64)
        if b'"road pending"' in p.read_bytes()
        and read(p)["verdict"] == "road pending"
        and not (L / ("detail" + p.name[4:])).exists()
    }
    print(len(wanted), flush=True)
    for f in sorted(L.glob("screen?????")):
        k = f.name[-5:]
        if not wanted:
            break
        for q in read(W / ("cases" + k))["queue"]:
            if q["shape"] in wanted:
                smaller(k, q, pools)
                wanted.remove(q["shape"])
    assert not wanted
