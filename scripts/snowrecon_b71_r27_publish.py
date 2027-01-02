"""One disposition per former-town row, retaining original group indices."""

from snowrecon_b71_r27_replay import select as select27
from snowrecon_b71_r27_witness import witnesses
from snowrecon_b71_r27_run import *
from snowrecon_b71_r27_scope import scope, manifest
from snowrecon_b71_r27_census import OUTPUT

REPORT = Path("docs/snowrecon_b71_r27.json")
LEDGER = REPORT.with_name(REPORT.stem + "_search.json.gz")


def publish():
    assert scope() == read(P) and read(D / "before") == manifest()
    c, a = data24()
    native = json.load(gzip.open(P24 + "_native.json.gz"))
    rows = dict(map(json.loads, (D / "trials").open()))
    order = np.fromfile(D / "order", "<u4")
    assert np.array_equal(order, order27(c, a, native)) and np.array_equal(
        order[: len(rows)], list(rows)
    )
    assert sum(r["reason"] != "inset span" for r in rows.values()) == CAP
    selected = read(D / "selected")
    assert selected == select27(rows, a)
    front = [read(D / f"replay{i}") for i in selected[:20]]
    returns = REPORT.with_name(REPORT.stem + "_returns.json.gz")
    sites, context, votes = witnesses(selected[20:], rows, returns)
    status = np.frombuffer(gzip.decompress(Path(P24 + "_ledger.bin.gz").read_bytes()), "u1")
    later = json.load(gzip.open("docs/snowrecon_b71_r25_search.json.gz"))
    labels = LABELS[:7] + ["untested at cap", "lane 24 trial"]
    summary = {}
    for k, s in read(P)["towns"].items():
        t = c["towns"][k]
        subset = status[t["start"] : t["start"] + s["rows"]]
        counts = Counter(labels[x] for x in subset)
        old = sum(x["k"] == k for x in later.values())
        counts["lane 25 trial"] = old
        counts["untested at cap"] -= old
        if k == K:
            counts["untested at cap"] -= len(rows)
        summary[k] = dict(name=t["name"], **s, counts=counts, land=t["flags"])
    gains = read(D / "gain")
    results = Counter()
    used = set()
    for i, r in rows.items():
        assert status[i] == 7
        lots = [native["lots"][K][str(j)] for j in a[i]["idx"] if j]
        keys = {u for x in lots for u in x["keys"]}
        used.update(keys)
        r["partial"] = any(x.get("void") for x in lots) or any(not native["pins"][u] for u in keys)
        r["roles"] = [0] * len(lots)
        if "distance" in r:
            r["corridorUpperM"] = r.pop("distance")
        if r["reason"] == "clearance":
            r["margin"] = 10 - r["actual"]
        if all("lo" in x for x in lots):
            r["reliefBound"] = max(x["hi"] for x in lots) - min(x["lo"] for x in lots)
        low = min((x["lowest"] for x in lots if "lowest" in x), key=lambda x: x["z"])
        assert low["live"] == "pass"
        r.update(lowestM=low["z"], cm=low["cm"])
        if r["reason"] == "gain" and r["margin"] <= 5:
            r["profiles"] = gains[str(i)]
            assert all(l["additional"] for l in r["profiles"])
            r["discretion"] = "additional failures, no waiver"
        result = r.get("outcome", r["reason"])
        if r["reason"] == "no valid corridor start":
            result = "unresolved corridor start"
        elif r["partial"] and r["reason"] not in ("fit", "inset span"):
            result = "unresolved coverage"
        r["outcome"] = result
        results[r["reason"]] += 1
        summary[K]["counts"][result] += 1
    for x in front:
        r = rows[x["row"]]
        x["coverage"] = "coverage unresolved" if r["partial"] else "native profile"
    for t in summary.values():
        assert min(t["counts"].values()) >= 0 and sum(t["counts"].values()) == t["rows"]
    for u in used:
        p = locate20(u)
        assert (hashfile(p) if p.is_file() and p.stat().st_size else None) == native["pins"][u]
    LEDGER.write_bytes(
        gzip.compress(
            json.dumps(list(rows.items()), separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )
    census = json.load(gzip.open(OUTPUT))
    other = {
        k: {a: b for a, b in t.items() if a not in ("cells", "missing", "sets")}
        | dict(missingKeys=len(t["missing"]))
        for k, t in census["towns"].items()
    }
    prior = lane(26)
    z = dict(
        scope=read(P),
        summary=summary,
        results=results,
        gainSets=len(gains),
        gainLines=sum(map(len, gains.values())),
        closestGain=min(l["shortfallM"] for lines in gains.values() for l in lines),
        other=other,
        newSites=sites,
        context=context,
        votes=votes,
        partial=sum(r["partial"] for r in rows.values()),
        frontier=front,
        overlap=read(D / "overlap"),
        downloads=0,
        freeze=prior["freeze"]["verdict"],
        frozenID=next(iter(prior["newSites"])),
        restore=census["restore"],
        restoreOrder=census["restoreOrder"],
        conditions=census["conditions"],
        pins={
            p.name: hashfile(p)
            for p in [
                returns,
                OUTPUT,
                LEDGER,
                FILE,
                META,
                Path(P24 + "_native.json.gz"),
                Path(P24 + "_ledger.bin.gz"),
                REPORT.with_name("snowrecon_b71_r25_search.json.gz"),
            ]
        },
        nativeKeys=len(used),
        missingNative=sum(not native["pins"][u] for u in used),
    )
    write(REPORT, z)
    print(results, summary[K]["counts"], sum(x["road"]["exact"] for x in front))


if __name__ == "__main__":
    publish()
