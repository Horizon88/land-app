"""Recheck public parcel layers in memory against #532's exact contacts."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import collect
from collect66 import web, n, t, request, get, PRIOR, sh, u
from measure68 import TEMP, OUT, WORK, D, read, save, RANKS


def check(r):
    base = read(D / f"{r}.json")
    roots = base["roots"]
    mt = r != 356
    url = t.DNRC if mt else n.w.URLS["UT-Weber"]
    fields = ["PARCELID", "OwnerName"] if mt else ["PARCEL_ID", "OWN_TYPE"]
    key = fields[0]
    with patch.object(n.w, "request", request):
        anchors = list(
            n.w.raw(url, fields, key + " IN (" + ",".join(map(repr, roots)) + ")")
        )
        assert {a[key] for a, g in anchors} == set(roots)
        area = sh.union_all([g for a, g in anchors])
        hits = [
            (a, g)
            for a, g in n.w.raw(url, fields, box=area.buffer(0.0001).bounds)
            if g.intersects(area)
        ]
    raw = read(WORK / str(r))
    assert len(hits) == len(raw) == len(base["lots"])
    for a, g in hits:
        i = a[key]
        if not i or i == "99999999999999999":
            assert any(
                g.equals(sh.geometry.shape(v))
                for k, v in raw.items()
                if k.startswith("unkeyed-")
            )
        else:
            assert g.equals(sh.geometry.shape(raw[i]))
    order = roots + sorted(set(raw) - set(roots))
    result = dict(source=url, contacts=len(hits) - len(roots))
    if mt:
        vals = {a[key]: a["OwnerName"] for a, g in hits}
    else:
        ids = sorted(set(order + PRIOR))
        with ThreadPoolExecutor(3) as pool, patch.object(web, "get", get):
            pairs = dict(zip(ids, pool.map(web.identity, ids)))
        vals = {i: p[0] for i, p in pairs.items()}
        assert len(set(pairs[k] for k in PRIOR)) == 1
        assert all(all(pairs[k]) for k in PRIOR + roots)
        result["rank151"] = dict(
            lots=PRIOR,
            common_lots=sorted(set(roots) & set(PRIOR)),
            same_record=pairs[roots[0]][0] == pairs[PRIOR[0]][0],
            same_mailing=pairs[roots[0]][1] == pairs[PRIOR[0]][1],
            contacts={i: base["lots"][i]["contacts"] for i in PRIOR if i in raw},
        )
        assert not result["rank151"]["same_record"]
    blocks = u.blocks(order, vals)
    for i, b in blocks.items():
        assert (
            b["block"] == base["lots"][i]["block"]
            and b["kind"] == base["lots"][i]["kind"]
        ), i
    result["lots"] = blocks
    return result


if __name__ == "__main__":
    collect.WORK = TEMP
    for r in RANKS:
        print(r, flush=True)
        save(OUT / f"block{r}.json", check(r))
