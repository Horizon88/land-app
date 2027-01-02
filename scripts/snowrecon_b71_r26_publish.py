"""Re-prove trial roads after the census without expanding its search area."""

from snowrecon_b71_r26_replay import *
from snowrecon_b71_r26_scope import build as scope26


def publish():
    init()

    def locate(u):
        p = road25(u)
        return p if p.is_file() else D / p.name

    n.road.locate = locate
    n.road.features.cache_clear()
    scope = read(P)
    assert manifest() == read(D / "before") and scope26() == scope
    prior = doc("b71_r25")
    z = {
        k: prior[k]
        for k in [
            "newSites",
            "context",
            "former",
            "land",
            "neighbours",
            "price",
            "zone",
            "sites",
            "approach",
            "peaks",
        ]
    }
    z.update(
        scope=scope,
        freeze=read(D / "freeze"),
        restore="not run: gate closed",
        dem=read(D / "tiles"),
        roads=read(D / "roads"),
    )
    c = json.load(gzip.open(ROOT))
    q = c["queue"]
    rows = dict(map(json.loads, (D / "out").open()))
    rows.update(dict(map(json.loads, (D / "final").open())))
    z["counts"] = Counter(r["reason"] for r in rows.values())
    z["native"] = {
        u: hashfile(local(u)) for u in sorted({u for r in rows.values() for u in r.get("keys", [])})
    }
    for j, r in rows.items():
        if "distance" in r:
            r["corridorUpperM"] = r.pop("distance")
        if r["reason"] == "clearance":
            r["margin"] = 10 - r["actual"]
        r["roles"] = ["none"] * len(q[j]["group"])
    ledger = Path("docs/snowrecon_b71_r26_search.json.gz")
    ledger.write_bytes(
        gzip.compress(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode(), mtime=0)
    )
    atlas = Path("docs/snowrecon_b71_r26_atlas.json.gz")
    z["pins"] = {p.name: hashfile(p) for p in [atlas, ROOT, ledger]}
    z["atlas"] = {
        k: {u: v for u, v in t.items() if u != "cells"}
        for k, t in json.load(gzip.open(atlas))["towns"].items()
    }
    z["frontier"] = []
    for label, items in read(D / "replay").items():
        for x in items:
            x["road"], x["known"] = proof(x["road"]["base"], x["known"])
        print(
            label,
            sum(x["road"]["exact"] for x in items),
            sum(x["known"] < x.get("previousUpperM", 0) - 1e-6 for x in items),
            items[0]["known"],
            flush=True,
        )
        z["frontier"].extend(items)
    ref = "a5bcbb66102507d725056c7d6e5e22fd255e0a9f"
    hashes = {
        h.encode()
        for x in [*q.values(), *c["excluded"].values(), *z["frontier"]]
        for h in [x["shape"], *x["group"]]
    }
    hashes.update(h.encode() for h in doc("b71_r24")["members"].values())
    inputs = {}
    for suffix in [".json", "_plan.json.gz", "_ledger.json.gz"]:
        name = "docs/snowrecon_r177" + suffix
        raw = subprocess.check_output(["git", "show", ref + ":" + name])
        inputs[name] = sha(raw)
        assert not hashes.intersection(
            re.findall(rb"[0-9a-f]{64}", gzip.decompress(raw) if suffix.endswith("gz") else raw)
        )
    z["overlap"] = dict(ref=ref, inputs=inputs, intersection=0)
    write(Path("docs/snowrecon_b71_r26.json"), z)


if __name__ == "__main__":
    publish()
