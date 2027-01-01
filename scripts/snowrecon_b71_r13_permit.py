"""Refresh the published controls and superseded frontier, without new requests."""

from snowrecon_b71_r13_native import *
from snowrecon_b71_r12_delta import evaluate, measure_lots
import json, gzip


def land(cards):
    gs = pickle.loads((T / "wholeN").read_bytes())
    by = dict(zip(ids(gs), gs))
    hashes = sorted({h for c in cards for h in c["land"]["lots"]})
    checks = dict(zip(hashes, measure_lots(K, np.array([by[h] for h in hashes]))))
    boundaries = measure_lots(K, np.array([geom(dict(c, k=K)) for c in cards]))
    for c, (boundary, _) in zip(cards, boundaries):
        c["boundary"] = boundary["clips"]
        for h, t in c["land"]["lots"].items():
            record, allowed = checks[h]
            t.update(
                cuts=record["clips"],
                original_m2=record["original_m2"],
                retained_m2=record["retained_m2"],
            )
            if t["member"]:
                assert not record["trimmed"], (c["id"], h)
            if t["eligibility"] in ("protection", "A45", "national", "eligible"):
                t["eligibility"] = (
                    "eligible"
                    if not record["trimmed"]
                    else "permitted remainder" if allowed.area else "no remainder"
                )
    print("land", len(hashes), sum(d["trimmed"] for d, _ in checks.values()), flush=True)


def refresh():
    init()
    d = read(P + ".json")
    land(d["sites"])
    base = read(OLD + ".json")["correction"]
    d["controls"]["permitted"] = base["control"]
    for p in [OLD + s + ".json" for s in ("", "_forest", "_ledger")]:
        d["sources"][p] = hashfile(Path(p))
    prior = {r["shape"]: r for r in d["rows"]}
    from snowrecon_b71_r13_report import hashes

    assert d["scope"]["pins"] == [hashfile(T / u) for u in ("run161", "scope161")]
    banned = hashes(T / "run161") | hashes(T / "scope161")
    checked = set()
    affected = {}
    counts = collections.Counter()
    updates = {}
    for k, pin in base["pins"].items():
        p = Path(OLD + "_" + k + ".json.gz")
        assert hashfile(p) == pin
        g = json.loads(gzip.decompress(p.read_bytes()))
        checked.update(g["members"].values())
        scope = {tuple(t): h for h, t in g["superseded"].items() if h in prior}
        for h in set(g["lost"]) & set(prior):
            affected[h] = dict(reason="lost connection or member after trimming")
        for t, reason, value in g["stops"]:
            if tuple(t) in scope:
                affected[scope[tuple(t)]] = dict(reason=reason, value=value)
        queue = [q for q in g["cases"] if q.get("missing") and all(path(u).is_file() for u in q["keys"])]
        replay = evaluate(k, 13, path, queue) if queue else []
        extra = {q["shape"]: r for q, r in zip(queue, replay)}
        for q in queue:
            for u in q["keys"] + [
                z for road in extra[q["shape"]].get("roads", []) for z in road["tested"]
            ]:
                d["pins"][u] = hashfile(path(u))
        for q in g["cases"]:
            h = q["shape"]
            row = extra.get(h, q)
            counts[row["verdict"]] += 1
            if tuple(q["group"]) in scope:
                affected[scope[tuple(q["group"])]] = dict(shape=h, verdict=row["verdict"])
        assert set(scope.values()) <= affected.keys()
        updates[k] = extra
    assert not checked.intersection(banned)
    d["correction"] = dict(
        superseded=affected, updates=updates, outcomes=counts, memberHashes=len(checked), overlap=0
    )
    print("changed", len(affected), "additional", sum(map(len, updates.values())), counts)
    write(P + ".json", d)


def unproved(d):
    """The lane 13 native search also accepts sets with no straight-line witness."""
    from snowrecon_b71_r12_remainder import inventory

    init()
    correction = d["correction"]
    affected = correction["superseded"]
    by = collections.defaultdict(list)
    for r in d["rows"]:
        if affected.get(r["shape"], {}).get("reason") == "unresolved chord":
            by[r["k"]].append(r)
    for k, rows in by.items():
        gs, _, indices, _, _, trimmed, _ = inventory(k)
        queue = []
        for r in rows:
            group = r["group"]
            g = v.geo(
                sh.union_all(
                    [trimmed[i] if i in trimmed else v.local(gs[indices[i]]) for i in group],
                    grid_size=1e-6,
                )
            )
            queue.append(dict(group=group, shape=v.m.few.c.digest(g), keys=v.tilekeys(g)))
        for r, q, x in zip(rows, queue, evaluate(k, 13, path, queue)):
            affected[r["shape"]].update(q, **x)
            for u in q["keys"]:
                d["pins"][u] = hashfile(path(u)) if path(u).exists() else None
    print(collections.Counter(t["verdict"] for t in affected.values()))
    write(P + ".json", d)


if __name__ == "__main__":
    refresh()
    unproved(read(P + ".json"))
