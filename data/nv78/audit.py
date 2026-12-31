from leaders import *
import lots74 as lots, re
import snowrecon_search_gate2 as gate
from snowrecon_ut_blocks_finish import contact
from records import status

lots.WORK = edges.W = W


def sources():
    prior = set(read("data/gate74d/lots.json"))
    for f in Path("data/gate76d").glob("*-lots.json.gz"):
        prior.update(read(f))
    return prior


def inventory(s):
    data = read(W / ("nv.gz" if s == "NV" else "ut.gz"))
    hits = {
        ref: v
        for f in W.glob("locked-" + s + "*.hits.gz")
        for ref, v in read(f).items()
    }
    shapes = {}
    prior = sources()
    for ref, r in data.items():
        if s == "NV" and not r.get("off"):
            continue
        if ref not in hits:
            continue
        r["lots"] = []
        for c, i, v, h in hits[ref]:
            if not re.fullmatch("[A-Za-z0-9./ -]+", i) or not any(
                x.isdigit() for x in i
            ):
                r["lots"].append("unidentified")
                continue
            k = "|".join((s, c, i))
            r["lots"].append(k)
            if v is False:
                continue
            shapes.setdefault(k, set()).add(h)
    return data, {
        k: sh.union_all([sh.from_wkb(h) for h in sorted(a)]) for k, a in shapes.items()
    }


def cited(k):
    s, c, i = k.split("|")
    return i in exclude(s) or k in prev


prev = sources()


def ut():
    lots.areas()
    lots.fee("UT")
    lots.ski()
    for name in lots.SERVICES:
        lots.local_layer(name)
    lots.budget = lambda: int((W / "bytes").read_text())
    jobs = [(("UT", k[3:]), p) for k, p in inventory("UT")[1].items() if not cited(k)]
    print(len(jobs), flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lots.one, jobs))


if __name__ == "__main__":
    ut()
