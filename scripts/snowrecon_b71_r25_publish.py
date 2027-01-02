"""Join disjoint continuation outcomes to the frozen #795 row numbers."""

from snowrecon_b71_r25_run import *

BASE25 = "e9ed44abb94058eb4352d8771a40f42f07efae01"


def overlap(q):
    ref = "5306564918e17fe39e6694995132ae02e3007bff"
    ours = {h for x in q.values() for h in [x["shape"], *x["group"]]} | set(
        doc("b71_r24")["members"].values()
    )
    pins = {}
    for f in ["r174_census.json", "r174_ledger.json.gz", "r176_plan.json.gz", "r176_ledger.json.gz"]:
        path = "docs/snowrecon_" + f
        raw = subprocess.check_output(["git", "show", ref + ":" + path])
        keys = set(re.findall(rb"[0-9a-f]{64}", gzip.decompress(raw) if f.endswith("gz") else raw))
        assert not {x.encode() for x in ours} & keys
        pins[path] = sha(raw)
    return dict(
        base=ref,
        inputs=pins,
        intersection=0,
        scope="Run 177 uses the Hokkaido Run 176 remainder from the Run 174 pool.",
    )


def build25():
    init25()
    assert manifest() == read(D24 / "before")["moj"]
    old = doc("b71_r24")
    q = read(D25 / "queue")
    result = {}
    counts = {}
    for k in ["15226", "20583"]:
        with open(D25 / ("out" + k)) as f:
            for j, r in map(json.loads, f):
                assert j not in result and q[j]["k"] == k and r["reason"] != "fit"
                if "distance" in r:
                    r["corridorUpperM"] = r.pop("distance")
                result[j] = dict(**q[j], outcome=r, roles=["none"] * len(q[j]["group"]))
        counts[k] = Counter(x["outcome"]["reason"] for x in result.values() if x["k"] == k)
    assert result.keys() == q.keys()
    keys = sorted({u for x in result.values() for u in x["outcome"].get("keys", [])})
    ledger = Path(P25 + "_search.json.gz")
    ledger.write_bytes(
        gzip.compress(json.dumps({j: result[j] for j in q}, separators=(",", ":")).encode(), mtime=0)
    )
    z = dict(
        base=BASE25,
        ledger=hashfile(ledger),
        overlap=overlap(q),
        counts=counts,
        excluded=859064,
        untested=dict(former=0, north=0, deep=0, rest=0),
        native={u: hashfile(lookup(u)) for u in keys},
        frontier=read(D25 / "proofs"),
        dem=read(D25 / "tiles"),
        roads=read(D25 / "roadlog"),
        sources=read(D25 / "public"),
        zone=read(D25 / "zones"),
        price=read(D25 / "valuation"),
        newSites={},
        network=hashfile(D25 / "network"),
        local=hashfile(C / "chubu/local"),
    )
    for k in [
        "land",
        "neighbours",
        "context",
        "risk",
        "sites",
        "approach",
        "peaks",
        "control",
        "former",
    ]:
        z[k] = old[k]
    for h, x in old["newSites"].items():
        entry = {
            k: x[k]
            for k in [
                "id",
                "town",
                "lift",
                "roles",
                "road",
                "endGap",
                "one",
                "travel",
                "route",
                "topGap",
                "upperCat",
                "flow",
            ]
        }
        entry["trial"] = {k: v for k, v in x["trial"].items() if k != "status"}
        entry.update(read(D25 / "grades")[h])
        entry["status"] = (
            "survey pass, pre-report items open: affiliation, winter access, rights, valuation, title restrictions and sale status unknown"
        )
        z["newSites"][h] = entry
    write(Path(P25 + ".json"), z)


if __name__ == "__main__":
    build25()
