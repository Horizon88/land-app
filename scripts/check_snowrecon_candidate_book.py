"""Check the Plot Swipe book against audited source products and pinned DSM tiles."""

import json
import re

import snowrecon_candidate_book as book


def privacy(x):
    if isinstance(x, dict):
        for k, v in x.items():
            book.require(
                not re.search(
                    "owner|proprietor|address|氏名|所有者|住所|登記名義",
                    k,
                    re.IGNORECASE,
                ),
                "personal field",
            )
            privacy(v)
    elif isinstance(x, list):
        for v in x:
            privacy(v)


def check(data):
    privacy(data)
    rows = data["groups"]
    book.require(data["decisions"] == book.decisions(rows), "switch totals")
    book.require(book.SHEET.read_text() == book.sheet(data), "decision sheet drift")
    originals = {s["id"]: s for s in book.additions()}
    ids = [c["id"] for s in rows for c in [s, *s["alternatives"]]]
    book.require(
        len(ids) == len(set(ids)) and originals.keys() <= set(ids), "new site coverage"
    )
    for s in rows:
        if s["id"] in originals:
            ref = originals[s["id"]]
            for k, v in ref.items():
                if k == "view":
                    book.require(
                        s[k]["gsi"] == v["gsi"] and s[k]["bare"] == v["bare"], "GSI"
                    )
                else:
                    book.require(s[k] == v, "source " + k)
    book.require(rows == sorted(rows, key=book.ranking), "order")
    sites = {r["id"]: r["site"] for r in book.inputs.cached_payload(book.inputs.LOT_MIN)["rows"] if "site" in r}
    book.require([r["id"] for r in data["reductions"]] ==
                 sorted(sites, key=lambda k: sites[k]["lot_count"]), "reduction order")
    seen = set()
    for i, s in enumerate(rows, 1):
        book.require(i == s["rank"] and s["lookup_now"] == book.lookup(s), "lookup")
        site = sites.get(s["id"], s)
        primary = s.get("primary_hashes", s["audit"]["hashes"])
        book.require(primary == site["audit"]["hashes"] and
                     len(primary) == s["lot_count"] and
                     set(primary) <= set(s["audit"]["hashes"]) and
                     s["pitch"] == book.minimum.label(len(primary)), "primary lots")
        hashes = set()
        for c in [s] + s["alternatives"]:
            lots = {p["hash"] for p in c["map"]["parcels"]}
            book.require(
                lots == set(c["audit"]["hashes"]) and not lots & seen,
                "audit or duplicate",
            )
            hashes.update(lots)
        seen.update(hashes)
        features = s["layers"]
        if "file" in features:
            features = book.read("docs/" + features["file"])
        if not features.get("pending"):
            book.require(
                {f["properties"]["layer"] for f in features["features"]}
                == {"returnPitch", "liftFit", "liftGap"},
                "layers",
            )
        book.require(set(s["view"]["dsm"]) == set(data["targets"]), "targets")
    book.require(book.PACKET.read_bytes() == book.packet(data).encode(), "packet drift")
    print(
        len(rows),
        "groups,",
        len(seen),
        "unique lots,",
        sum(s["lookup_now"] for s in rows),
        "lookup groups",
    )


if __name__ == "__main__":
    book.snapshot()
    data = book.inputs.cached_payload(book.inputs.CANDIDATE_BOOK)
    check(data)
    replay = json.loads(book.layers.encode(book.build()))
    book.require(data == replay, "candidate book drift")
    print("Source fields, stamped audits, switch counts and DSM replay OK")
