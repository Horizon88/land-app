"""Freeze B72 members and every 5 m contact of the 216 road configurations."""

import snowrecon_hok_b71_r2 as h

FILE = "scripts/snowrecon_hok_b71_r3_scope.json"
SOURCES = {"147": "9fb52970", "148": "64f78cb1354a74be16bb52a8afcc5561bb55153e"}


def make():
    a, b = [h.read(h.T / k) for k in SOURCES]
    assert len(b["rows"]) == 216
    members = {a["graph"]["ids"][i] for r in b["rows"] for i in a["cases"][r["id"]]["group"]}
    c = h.read("docs/snowrecon_r145_census.json")
    ids = h.eligible(c)
    t = b["terrain"]
    assert len(t["groups"]) == len(t["codes"]) and sum(k != 1 for k in t["codes"]) == 188413
    strict = {ids[i] for row, k in zip(t["groups"], t["codes"]) if k != 1 for i in row}
    code = "01409"
    assert {c["lots"][k]["code"] for k in members} == {code}
    h.m.parse(code)
    pp = h.pickle.loads((h.T / ("whole-" + code)).read_bytes())
    parts = {h.m.few.c.digest(g): g for g, _ in pp}
    footprint = h.local(h.sh.union_all([parts[k] for k in members]))
    border = h.local(h.m.municipalities()[(code, "赤井川村")])
    assert border.covers(footprint.buffer(5))
    contacts = {}
    for k, g in parts.items():
        if k not in members and g.intersects(h.geo(footprint.envelope.buffer(6))):
            gap = footprint.distance(h.local(g))
            if gap <= 5:
                contacts[k] = gap
    return dict(
        revisions=SOURCES,
        pins={k: h.m.digest(h.T / k) for k in SOURCES},
        prior={str(k): h.m.digest(k) for k in [h.ex.PATH, h.scope.FILE]},
        members=sorted(members),
        contacts=contacts,
        strict=sorted(strict),
    )


if __name__ == "__main__":
    h.dump(FILE, make())
