"""County operating-polygon references and cached distance tables. No durable identity keys."""

from layouts import *


def references(c, keys, polys, areas):
    refs = set()
    for g in areas.values():
        if g.area and g.intersects(transform(xy, counties[c])):
            refs.update(
                i
                for i, p in polys.items()
                if g.intersects(p) and g.intersection(p).area
            )
    selected = sorted(refs | keys)
    fields = read(folder(c) / "fields")
    oid = fields[0]
    cols = {
        "Shoshone": ["Owner_Full"],
        "Custer": ["Owner"],
        "Clearwater": [
            "Owner1",
            "Owner2",
            "OwnerStr",
            "OwnerCity",
            "OwnerSt",
            "OwnerZip",
        ],
        "Blaine": [
            "Owner1",
            "Owner2",
            "Mail_Adrs1",
            "Mail_Adrs2",
            "Mail_Adrs3",
            "Mail_Adrs4",
            "Mail_Adrs5",
        ],
        "Boundary": ["owner_1"],
    }[c]
    url = next(u for k, u, s, b in jobs() if k == c)
    identities = {}
    for j in range(0, len(selected), 700):
        features = api(
            url,
            objectIds=",".join(map(str, selected[j : j + 700])),
            outFields=",".join([oid] + cols),
            returnGeometry="false",
        )["features"]
        for f in features:
            a = f["attributes"]
            vals = [" ".join(str(a[k] or "").upper().split()) for k in cols]
            name = identity(vals[:2])[0]
            mail = tuple(t for t in vals[2:] if t)
            complete = (
                len(mail) == 4
                if c == "Clearwater"
                else len(mail) >= 2 and bool(re.search(r"\b\d{5}\b", " ".join(mail)))
            )
            identities[int(a[oid])] = (name, mail if complete else ())
    assert set(identities) == set(selected)
    return {
        i: dict(
            operating_references=len(refs),
            comparable=(
                sum(all(identities[j]) for j in refs) if all(identities[i]) else 0
            ),
            entity_hit=any(same(identities[i][0], identities[j][0]) for j in refs),
            tuple_hit=all(identities[i])
            and any(identities[i] == identities[j] for j in refs),
        )
        for i in keys
    }


def run():
    areas = resorts()
    requests = []
    records = {}
    for c in sorted({b["county"] for b in ranked()[:20]}):
        keys = {i for b in ranked()[:20] if b["county"] == c for i in b["parts"]}
        polys = dict(rows(c))
        k = W / (c + ".references")
        if not k.exists():
            write(k, references(c, keys, polys, areas))
        records[c] = read(k)
        print(
            c, len(keys), sum(v["tuple_hit"] for v in records[c].values()), flush=True
        )
        for i in keys:
            requests.append(
                [c + str(i), None, None, sh.geometry.mapping(transform(ll, polys[i]))]
            )
        for j, b in enumerate(ranked()[:20], 1):
            if b["county"] == c:
                requests.append(
                    [
                        str(j),
                        None,
                        None,
                        sh.geometry.mapping(
                            transform(ll, sh.union_all([polys[i] for i in b["parts"]]))
                        ),
                    ]
                )
    directory = Path.home() / ".cache/snowrecon/story/access"
    access.sources(directory)
    result = access.build(directory, [("audit", requests)])
    write(W / "travel", {k: travel(result, k) for k in result["plots"]})


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
