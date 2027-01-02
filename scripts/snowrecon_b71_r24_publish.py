"""Reduce frozen groups and native evidence into an offline, auditable packet."""

from snowrecon_b71_r24_report import *


def publish():
    c, a = data24()
    code = np.frombuffer(gzip.decompress(Path(P24 + "_ledger.bin.gz").read_bytes()), "u1")
    rows = rows24()
    order = read(D24 / "order")
    assert len(order) == len(rows) == 60000 and set(order) == set(rows)
    prior = doc("b71_r23")
    selected = read(D24 / "selected")
    assert len(selected) == 20
    z = packet()
    towns = {}
    for k, t in c["towns"].items():
        towns[k] = dict(
            name=t["name"],
            whole=t["whole"],
            flags=t["flags"],
            passing=t["passing"],
            hectares=t["hectares"],
            unknown=t["unknown"],
            counts=t["counts"],
            missingRoad=len(t["missing"]),
            roadKeys=len(t["road"]),
            lots=len(t["ids"]),
        )
    data = []
    for i in order:
        r = rows[i]
        assert r["reason"] != "fit"
        row = {k: r[k] for k in ("reason", "actual", "margin", "span", "valid", "bases") if k in r}
        row["roles"] = [0] * int(np.count_nonzero(a[i]["idx"]))
        data.append([i, row])
    Path(P24 + "_search.json.gz").write_bytes(
        gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0)
    )
    z.update(
        base=BASE,
        towns=towns,
        overlap=c["overlap"],
        bounds=dict(zip(LABELS, np.bincount(code).tolist())),
        results=Counter(r["reason"] for r in rows.values()),
        frontier=[read(D24 / ("replay" + str(i))) for i in selected],
        control=read(D24 / "control"),
        sites=prior["sites"],
        approach=prior["approach"],
        peaks=prior["peaks"],
        format=dict(
            groups=c["format"],
            ledger="One byte per zero-based group row. Codes in bounds order. Prior split in census counts. Unsearched groups get no lot credit.",
            search="Ranked [row, result]. Role 0 per lot means no qualifying route, necessary road connection or capacity. Frontier roles give metres on failed witness only. Incomplete native coverage stays unresolved outside sampled lines.",
            native="Bounds by 1-based lot offset in each town. Sum area and take diagonal between combined box sides inset 10 m for upper bounds. Thresholds 6000 + 100π m² and 300 m. Native high minus low includes 18 m halo. Only complete relief under 140 m excluded. Lowest observed corridor cell uses G02-22. Missing pins null. No fill.",
            rank="Former resort belt first, relief descending, 15–25° bound angle preferred, view unknown throughout, then fewest lots and frozen row.",
            restore="Gated. No archive requests. 23 preserved pins checked in persistent SnowRecon cache, outside moj. Separate moj manifest unchanged. No new Stage 2 tiles.",
        ),
    )
    z["pins"] = {p.name: hashfile(p) for p in Path("docs").glob("snowrecon_b71_r24_*.gz")}
    write(Path(P24 + ".json"), z)


if __name__ == "__main__":
    publish()
