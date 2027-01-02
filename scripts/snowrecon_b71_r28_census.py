"""Store graph, deterministic enumeration, all exact bound inputs and aggregate counts."""

from snowrecon_b71_r28_tiles import *

CENSUS = PREFIX + "_census.json.gz"


def census():
    sc = packed(SCOPE)
    out = {}
    for k in TOWNS:
        t = read(D / ("graph" + k))
        t["roadLower"] = read(D / "negative")[k]
        for j, lower in t["roadLower"].items():
            assert t["held"][int(j)] == 1
            if lower <= 1000:
                t["held"][int(j)] = 2
        t["counts"] = read(D / ("counts" + k))
        assert sum(t["flags"].values()) + len(t["ids"]) == t["whole"]
        assert len(t["held"]) == len(sc["towns"][k]["hashes"])
        assert t["counts"][0] and sum(t["counts"][0]) == sum(d <= 1000 for d in t["dist"])
        print(k, sum(map(sum, t["counts"])), Counter(t["held"]))
        out[k] = t
    save(
        CENSUS,
        dict(
            towns=out,
            events=read(D / "roadsDone"),
            scope=hashfile(SCOPE),
            enumerator=hashfile(Path("scripts/snowrecon_b71_r28_graph.cpp")),
            held=["corridor proven", "no confirmed road within 1,000 m", "unproven at budget"],
            bound=[
                "area ceiling",
                "inset diagonal ceiling",
                "pending native evidence and union comparison",
            ],
        ),
    )


if __name__ == "__main__":
    census()
