"""Per-parcel historical matches. No identity or query crosswalk on disk."""

from prepare113 import *
from itertools import combinations
from supplement101 import normalize, ut63


def token(v):
    names = tuple(
        sorted(filter(None, [normalize(v[f] or "") for f in ("Name", "Name2")]))
    )
    t = ut63.postal((v["MailAddres"] or "").replace("#", " UNIT "))
    t = re.sub(r"(\d{5}) ?\d{4}$", r"\1", t)
    if not names or not re.search(r" [A-Z]{2} \d{5}$", t) or len(t.split()) < 5:
        return "incomplete", None
    return "historical complete", (names, t)


def one_lot(i):
    url, cols = urls["Wasatch"]
    try:
        rows = query(url, cols, "PARCEL_ID=" + literal(i))
        if not rows:
            return "absent", None
        if len(rows) != 1:
            return "ambiguous", None
        v = rows[0]["attributes"]
        return token(v)
    except Exception as e:
        return error(e), None


def shapes113():
    raw, public = [
        {k: sh.from_wkb(v) for k, v in read(W / f).items()}
        for f in ["sgid113", "masks113"]
    ]
    return {i: shared.permitted_footprint(g, public) for i, g in raw.items()}


def run(lookup=one_lot):
    lots = shapes113()
    ids = sorted(lots)
    with ThreadPoolExecutor(3) as pool:
        observations = list(pool.map(lookup, ids))
    groups = {}
    out = {}
    for i, (status, token) in zip(ids, observations):
        block = groups.setdefault(token, "B" + str(len(groups) + 1)) if token else None
        p, checks = lots[i]
        out[i] = dict(status=status, block=block, checks=checks, retained_m2=p.area)
    pairs = []
    for i, j in combinations(ids, 2):
        p, q = lots[i][0], lots[j][0]
        edge = p.boundary.intersection(q.boundary).length
        same = bool(out[i]["block"] and out[i]["block"] == out[j]["block"])
        pairs.append(
            dict(
                a=i,
                b=j,
                edge_m=edge,
                overlap_m2=p.intersection(q).area,
                same=same,
                eligible=bool(edge > 0 and same),
            )
        )
    write(D / "blocks.json", dict(lots=out, pairs=pairs))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
