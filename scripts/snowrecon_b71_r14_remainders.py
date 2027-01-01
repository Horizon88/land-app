"""Audit the vertical margins added by the #668 restack using only the frozen cache."""

from snowrecon_b71_r14_native import *
from snowrecon_b71_r12_remainder import inventory
import gzip, json


def audit_remainders():
    init()
    revised = prev()["correction"]
    pending = defaultdict(list)
    for k, pin in read(OLD + ".json")["correction"]["pins"].items():
        p = Path(OLD + "_" + k + ".json.gz")
        assert hashfile(p) == pin
        for q in json.loads(gzip.decompress(p.read_bytes()))["cases"]:
            q.update(revised["updates"][k].get(q["shape"], {}))
            if (
                q.get("reason") in ("gain", "native relief ceiling", "median", "p25")
                and q.get("margin", 999) <= 5
            ):
                pending[k].append(q)
    for h, t in revised["superseded"].items():
        if (
            t.get("reason") in ("gain", "native relief ceiling", "median", "p25")
            and t.get("margin", 999) <= 5
        ):
            k = next(x["k"] for x in prev()["rows"] if x["shape"] == h)
            pending[k].append(t)
    rows = {}
    for k, queue in pending.items():
        if any(q["reason"] == "gain" for q in queue):
            gs, _, indices, _, _, trimmed, _ = inventory(k)
        for q in queue:
            h = q["shape"]
            a = dict(
                lanes=["permitted replay"],
                k=k,
                group=q["group"],
                gate=q["reason"],
                actual=q["actual"],
                margin=q["margin"],
                status="not eligible",
            )
            if q["reason"] == "gain":
                g = v.geo(
                    sh.union_all(
                        [trimmed[i] if i in trimmed else v.local(gs[indices[i]]) for i in q["group"]],
                        grid_size=1e-6,
                    )
                )
                assert v.m.few.c.digest(g) == h
                d = native(dict(q, k=k), g)
                assert d["margin"] == q["margin"] and d["review"]["otherMisses"]
                a.update(reason="Other gates missed", checks=d["review"])
            else:
                assert q["reason"] == "native relief ceiling"
                a.update(
                    reason="The strict 150 m return still fails after a relief allowance.",
                    returnShortfallAtLeast=150 - q["actual"],
                )
            rows[h] = a
    print("additional", Counter(x["gate"] for x in rows.values()))
    write(T / "verticalDelta", rows)


if __name__ == "__main__":
    audit_remainders()
