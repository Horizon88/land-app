from cache78 import (
    pair,
    CONFIRMED,
    web,
    retrieve,
    patch,
    ut63,
    terms,
    normalize,
    edges,
    Path,
    ThreadPoolExecutor,
    read,
    write,
    us72,
)
from summary76 import meter
from datetime import date
import json, re, hashlib

D = Path("data/ut81")
W = edges.W = Path(".west/ut81")
W.mkdir(parents=True, exist_ok=True)
DATE = date.today().isoformat()
WEB = "UT-WEBER-230070012--230070039"


def save(k, v):
    write(D / (k + ".json"), dict(date=DATE, discretion_with_steep_review=True, data=v))


def queue():
    rows = {}
    for i, r in enumerate(read("data/gate76d/comparison.json")["records"]):
        p = r["path"]
        if WEB in p:
            county, k = "Weber", p[1]
        elif "UT-IRON-" in r["source"]:
            county, k = "Iron", p[1]
        elif any(s in r["source"] for s in ("ut71/", "ut72/", "gate74d/reported")):
            county, k = next(x for x in p if "|" in x).split("|")
        else:
            continue
        rows.setdefault(county + "|" + "+".join(sorted(k.split("+"))), []).append(
            dict(index=i, **r)
        )
    return rows


def weber():
    keys = sorted(
        {
            i
            for k in queue()
            if k.startswith("Weber")
            for i in k.split("|")[1].split("+")
        }
        | set(WEB[9:].split("--"))
    )
    with patch.object(web, "get", retrieve), ThreadPoolExecutor(4) as pool:
        refs = list(pool.map(pair, sorted(CONFIRMED | {"230120138", "231530001"})))
        vals = list(pool.map(pair, keys))
    assert all(all(v) for v in refs)
    flags = {
        k: dict(
            ut63.comparison(v, refs),
            comparable=bool(all(v)),
            term=bool(v[0] and terms(v[0])),
            same=[j for j, b in zip(keys, vals) if v[0] and b[0] == v[0]],
        )
        for k, v in zip(keys, vals)
    }
    save("weber", flags)
    print(flags)


if __name__ == "__main__":
    weber()
