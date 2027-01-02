"""Second ring and public field availability, with no identity payload saved."""

from corners117 import *


def run():
    rows = get117("corners")
    old = exclusions()
    out = {}
    for v in rows:
        c = v["county"]
        if v["anchor"] in old:
            assert not v["layouts"]
            v["status"] = "prior or excluded ID"
            continue
        if v["identity"] == "unknown":
            out[c] = {}
            for label, url in [
                ("SGID", edges.SOURCE.format(c)),
                ("LIR", fl.sources("UT", c)[0].removesuffix("/query")),
            ]:
                try:
                    fields = [
                        a["name"].upper()
                        for a in edges.get(url, params={"f": "json"}).json()["fields"]
                    ]
                    out[c][label] = dict(
                        entity_field=any(
                            re.search("OWNER_NAME|OWN_NAME|OWNERNME|OWNER1|NAME_ONE", k)
                            for k in fields
                        ),
                        mail_field=any(re.search("MAIL|PSTL", k) for k in fields),
                    )
                except Exception as e:
                    out[c][label] = type(e).__name__
        if "extension_ring" in v:
            continue
        for r in v["ring"]:
            if r["relation"] != "same":
                continue
            i = r["lot"]
            h = sh.from_wkb(read(W / "shapes")[v["block"] + "-2"])
            lots = query(c, h.buffer(150))
            h = lots[i, "Private"]
            lots = query(c, h.buffer(100))
            h = lots[i, "Private"]
            t = token(c, i, h)
            ring = []
            for (j, kind), q in lots.items():
                if i == j or q.distance(h) > 5:
                    continue
                length = h.boundary.intersection(q.boundary).length
                if kind != "Private":
                    reason = "public or other class"
                elif j in old:
                    reason = "prior or excluded ID"
                elif not length:
                    reason = "no shared edge"
                else:
                    a = token(c, j, q)
                    reason = (
                        "unknown"
                        if not t or not a
                        else (
                            "same"
                            if a == t
                            else (
                                "partial"
                                if any(x == y for x, y in zip(a, t))
                                else "different"
                            )
                        )
                    )
                ring.append(
                    dict(
                        lot=j,
                        relation=reason,
                        edge_m=length,
                        overlap_m2=h.intersection(q).area,
                        gap_m=h.distance(q),
                    )
                )
            v["extension_ring"] = ring
            save117("corners", rows)
    save117("corners", rows)
    save117("fields", out)
    save117("forest-pace", read(W / "pace")[len(get117("pace")) :])


if __name__ == "__main__":
    with patch.object(edges.requests, "request", request):
        run()
