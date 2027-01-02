from search121 import *
import recovery119 as replay
from collections import Counter
from functools import lru_cache


@lru_cache(None)
def sixth(lat, lon):
    g = replay.gates
    eligible = []
    for km, k in sorted(
        (g.sl.distance((lat, lon), pos), k) for k, (_, _, pos) in g.inventory().items()
    ):
        if g.annual(k):
            eligible.append((k, km))
            if len(eligible) == 6:
                return eligible[-1]


def near(row):
    fit = row.get("fit", {})
    if fit.get("n") == 5:
        row["sixth"] = sixth(*row["origin"][::-1])
        assert row["sixth"][1] > 60 and row["fit_status"] == "floor_near_miss"


if __name__ == "__main__":
    with live(), patch.object(replay.gates.sl, "fetch", replay.local):
        inv.COUNTIES = [c for c in counties if (m.W / (c + ".gz")).exists()]
        inv.inventory()
        rows = m.load("inventory")
        for a in rows:
            near(a)
        m.save("inventory", rows)
        print(Counter((a["county"], a.get("fit_status"), a["status"]) for a in rows))
