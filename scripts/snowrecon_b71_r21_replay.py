"""Re-run the closest individual measured misses and recover their actual references."""

from snowrecon_b71_r21_void import *


def census21():
    plan = read(U / "plan")
    jobs = {t["shape"]: t for t in plan["jobs"]}
    trials = {}
    misses = []
    for h, q in jobs.items():
        path = U / ("partial" + h)
        r = read(path if path.exists() else U / ("void" + h))
        assert r["share"] is not None
        trials[h] = r
        for t in r["parts"]:
            assert not t.get("safe")
            if t.get("verdict") == "fail":
                misses.append((t["relative"], h, t["piece"], t))
    return plan, jobs, trials, sorted(misses)


def replay():
    setup20()
    islands.C = U
    islands.locate19 = locate20
    plan, jobs, trials, misses = census21()
    pools = facilities()
    seen = set()
    out = []
    for _, h, j, t in misses:
        if t["shape"] in seen:
            continue
        seen.add(t["shape"])
        q = jobs[h]
        snapshot = {}

        def capture(q, site):
            d = native(q, site)
            if v.m.few.c.digest(site) == t["shape"]:
                snapshot.update(d)
            return d

        full = v.tilekeys
        with patch.object(islands, "native", capture), patch.object(
            v, "tilekeys", lambda g: [u for u in full(g) if locate20(u).exists()]
        ):
            r = islands.search(dict(q, keys=[u for u in q["keys"] if locate20(u).exists()]))
        assert r["parts"] == trials[h]["parts"] and r["share"] == trials[h]["share"]
        d = snapshot
        points(d)
        base = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        b = d.get("review", {}).get("snow") or base
        out.append(
            dict(
                t,
                origin=h,
                k=q["k"],
                snow=b,
                travel=travel(b["point"], pools),
                basis="measured base" if "selected" in d or "review" in d else d["basis"],
                replay=fingerprint(d),
            )
        )
        print(len(out), h[:8], t["reason"], t["margin"], flush=True)
        if len(out) == 20:
            break
    write(U / "front", out)


if __name__ == "__main__":
    replay()
