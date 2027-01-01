"""Row-addressable differential ledger. Immutable terminal records stay in source order."""

from snowrecon_b71_r15_roads import *
from snowrecon_b71_r10_report import facilities, travel


def gate(reason):
    if reason in ("contributor", "box", "span", "area", "10 m inset length upper bound"):
        return "bounds"
    if reason in (
        "native relief ceiling",
        "missing keys",
        "no DEM1A tiles",
        "incomplete DEM1A",
        "no DEM1A coverage",
        "partial DEM1A",
    ):
        return "relief"
    if reason in ("median", "p25", "votes", "partial coverage or unresolved route"):
        return "return"
    if reason == "snow":
        return "snow"
    if reason == "road":
        return "road"
    if reason in ("survey pass", "road review"):
        return "land"
    return "lift"


def compact(d):
    return {
        a: d[a]
        for a in (
            "reason",
            "actual",
            "margin",
            "limit",
            "unit",
            "relative",
            "pixels",
            "valid",
            "review",
            "strictReturnShortByAtLeast",
            "discretion",
        )
        if a in d
    }


def reconcile(k):
    g = ledger15(k)
    s = g["stops"]
    old = g["cases"]
    later = prev()["correction"]["updates"][k]
    f = fourteen()
    history = {tuple(r["group"]): h for h, r in f["rows"].items() if r["k"] == k and h in f["results"]}
    link = {}

    def prior(i):
        if i < len(s):
            return "fail", s[i][1]
        x = old[i - len(s)]
        d = later.get(x["shape"], x)
        h = history.get(tuple(x["group"]))
        if h and d["verdict"].startswith("unresolved"):
            link[i] = h
            if x["shape"] == h:
                d = f["results"][h]
        verdict = d["verdict"]
        if verdict == "discretion candidate, pending":
            review = f["vertical"][x["shape"]]
            assert review["status"] == "not eligible"
            verdict = "fail"
        return verdict, d.get("reason") or verdict

    jobs = read(W / ("cases" + k))
    pre = set(read(W / ("pre" + k)))
    measured = set(read(W / ("post" + k)))
    bounds = jobs["bounds"]
    roads = read(W / "roads15")
    newRoads = set(read(W / "used16"))
    idx = {}
    pool = []
    dictionary = {}
    records = defaultdict(list)
    marked = {}
    missing = set()
    demand = Counter()
    last = Counter()
    top = []
    for q in jobs["queue"]:
        i = q["row"]
        h = q["shape"]
        if h not in idx:
            idx[h] = len(pool)
            keys = q["keys"]
            for u in keys:
                dictionary.setdefault(u, len(dictionary))
            if h in measured:
                d = read(W / ("test" + h))
                result = compact(d)
                verdict = d["verdict"]
                if verdict == "road pending":
                    r = roads[h]
                    verdict = r["verdict"]
                    result.update(
                        reason="road" if verdict not in ("survey pass", "road review") else verdict
                    )
                    if verdict == "fail":
                        result.update(actual=r["distance"], limit=1000, margin=r["excess"], unit="m")
                if verdict == "fail" and "relative" in d:
                    top.append((d["relative"], h, dict(q, k=k)))
                if verdict == n.native.VOID:
                    verdict = "unresolved (no DEM1A)"
                result.update(verdict=verdict)
            else:
                result = dict(verdict="unresolved (native coverage)", reason="missing keys")
                missing.update(t for t in keys if not locate15(t).exists())
            pool.append([h, [dictionary[t] for t in keys], h in pre, result])
        records[i].append([q.get("piece"), idx[h]])
    keylist = list(dictionary)
    phases = []
    outcomes = []
    labels = {}
    for i, j, why, x in bounds:
        if i not in records:
            marked[i] = why
    start = Counter()
    end = Counter()
    reached = Counter()
    byreason = Counter()
    ranks = {"survey pass": 0, "road review": 1, "fail": 3}
    selected = {}
    for i in range(len(s) + len(old)):
        verdict, why = prior(i)
        stage = "complete"
        if i in records:
            rows = [pool[j] for _, j in records[i]]
            already = verdict == "fail" and i in link
            stage = "complete" if already else "offline" if all(t[2] for t in rows) else "needs keys"
            if stage == "offline" and any(
                h in roads
                and any(r.get("needed") or newRoads.intersection(r["tested"]) for r in roads[h]["roads"])
                for h, _, _, _ in rows
            ):
                stage = "needs keys"
            if not already:
                j = min(range(len(rows)), key=lambda j: ranks.get(rows[j][3]["verdict"], 2))
                d = rows[j][3]
                verdict = d["verdict"]
                why = d.get("reason") or verdict
                if len(rows) > 1:
                    selected[i] = j
            if verdict.startswith("unresolved"):
                todo = {u for _, j in records[i] for u in pool[j][1] if keylist[u] in missing}
                demand.update(todo)
                if len(todo) == 1:
                    last.update(todo)
        elif i in marked:
            why = marked[i]
            stage = "offline"
        elif verdict.startswith("unresolved"):
            stage = "needs keys"
            why = "incomplete DEM1A" if why == verdict else why
            if verdict == n.native.VOID:
                verdict = "unresolved (no DEM1A)"
        assert verdict in ranks or verdict.startswith("unresolved"), (i, verdict)
        phases.append({"complete": "C", "offline": "O", "needs keys": "K"}[stage])
        code = labels.setdefault((verdict, gate(why), why), chr(65 + len(labels)))
        outcomes.append(code)
        start[stage] += 1
        end[verdict] += 1
        reached[gate(why)] += 1
        byreason[why] += 1
    return (
        dict(
            count=len(s) + len(old),
            stops=len(s),
            prior="".join(phases),
            final="".join(outcomes),
            labels={c: a for a, c in labels.items()},
            before=start,
            after=end,
            gate=reached,
            reasons=byreason,
            keys=keylist,
            missing=sorted(dictionary[t] for t in missing),
            pool=pool,
            pieces=records,
            bounds=bounds,
            choice=selected,
            history=link,
            remaining=[[keylist[u], n, last[u]] for u, n in demand.items()],
        ),
        sorted(top)[:20],
    )
