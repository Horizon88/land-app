"""Trace each former stop to the controlling source or an appended eligible index."""

from snowrecon_b71_r12_readmit import *
from snowrecon_b71_r12_evidence import P
from snowrecon_b71_r10_restore import pins


def publish():
    configure()
    ledger = read(P + "_ledger.json")
    data = read(P + ".json")
    scope = set(ledger["run160"]["ids"])
    forest = {}
    graph = {}
    keys = set()
    sources = pins()
    admitted = 0
    outcomes = collections.Counter()
    for k in priority():
        assert not k.startswith("01")
        f = read(T / ("forest" + k))
        delta = read(T / ("delta" + k))
        assert scope.isdisjoint(delta["members"].values())
        assert scope.isdisjoint(f)
        assert {h for h, t in f.items() if t["admitted"]} == {delta["members"][i] for i in delta["new"]}
        for t in f.values():
            t.pop("index")
        for i in delta["new"]:
            f[delta["members"][i]]["ordinal"] = int(i)
        admitted += len(delta["new"])
        forest[k] = f
        rows = read(T / ("extra" + k))
        assert delta.pop("sets") == [r["group"] for r in rows]
        for row in rows:
            keys.update(row.pop("keys", []))
            if row.get("verdict") == "fail":
                row["relative"] = read(T / ("trial" + row["shape"]))["relative"]
                assert row["relative"] > ledger["results"][ledger["top"][-1]]["relative"]
            assert row.get("verdict") != "road pending"
            outcomes[row.get("verdict", row["reason"])] += 1
        delta["cases"] = rows
        graph[k] = delta
    swaps = []
    for q in read(T / "swaps"):
        d = read(T / ("trial" + q["shape"]))
        keys.update(q["keys"])
        swaps.append(
            dict(
                shape=q["shape"],
                group=q["group"],
                **{
                    a: d[a] for a in ("reason", "verdict", "margin", "actual", "limit", "unit") if a in d
                },
            )
        )
        if d["verdict"] == "road pending":
            swaps[-1].update(read(T / ("swap" + q["shape"])))
            keys.update(swaps[-1]["tested"])
        else:
            assert d["relative"] > ledger["results"][ledger["top"][-1]]["relative"]
    graph["15225"]["members"].update(read(T / "swapmembers"))
    for r in ledger["results"].values():
        for h, entry in r.get("perimeter", {}).items():
            review = forest[r["k"]].get(h)
            if review and review["admitted"]:
                entry["stop"] = None
    for card in data["sites"] + data["otherSites"] + data["north"]:
        k = "06322" if card["name"] == "西川町" else "15225"
        for h, t in card["land"]["lots"].items():
            if h in forest[k] and forest[k][h]["admitted"]:
                t["stop"] = None
    pre = {k[:2] for k in forest}
    files = [
        file for code in sorted(pre) for file in (f"A13-15_{code}_GML.zip", f"A45-24_{code}_SHP.zip")
    ]
    write(P + "_forest.json", dict(towns=forest, sources={f: sources[f] for f in files}))
    write(
        P + "_growth.json",
        dict(towns=graph, swaps=swaps, pins={key: hashfile(tilepath(key)) for key in sorted(keys)}),
    )
    write(P + "_ledger.json", ledger)
    data["ledger"] = hashfile(Path(P + "_ledger.json"))
    data["forest"] = dict(
        expansions=[s for s in swaps if s["verdict"] == "pass"],
        checked=sum(map(len, forest.values())),
        admitted=admitted,
        swaps=len(swaps),
        outcomes=outcomes,
        pins={s: hashfile(Path(P + "_" + s + ".json")) for s in ("forest", "growth")},
    )
    print(data["forest"], collections.Counter(s["verdict"] for s in swaps), flush=True)
    write(P + ".json", data)


if __name__ == "__main__":
    publish()
