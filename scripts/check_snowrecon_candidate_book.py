"""Replay the standalone book, including XML audit, input hashes and both sight surfaces."""

import json
import re

import snowrecon_candidate_book as book


def privacy(x):
    if isinstance(x, dict):
        for k, v in x.items():
            book.require(
                not re.search(
                    "owner|proprietor|address|氏名|所有者|住所|登記名義", k, re.IGNORECASE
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
    book.require(rows == sorted(rows, key=book.ranking), "order")
    seen = set()
    for i, s in enumerate(rows, 1):
        book.require(i == s["rank"] and s["lookup_now"] == book.lookup(s), "lookup")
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
    # Re-run from raw pinned sources rather than trusting cached output fields.
    replay = json.loads(book.layers.encode(book.build()))
    data = book.read(book.REPORT)
    check(data)
    book.require(data == replay, "candidate book drift")
    print(
        "Source fields, MOJ/A13, registry, roads, routes, capacity, GSI and DSM replay OK"
    )
