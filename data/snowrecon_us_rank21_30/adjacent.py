from meter import WORK, guarded
import json, requests, itertools
from pathlib import Path
from unittest.mock import patch
from shapely.ops import transform
from snowrecon_broadwater5 import n, sh, contact, connection, URL

D = Path(__file__).parent
sites = {
    21: "48N01E211400 48N01E215000 48N01E217200 48N01E217800",
    25: "49043036101010000 49043131301010000",
    27: "0718291000",
    29: "04243314101010000",
    30: "04209408101010000",
}


def run(rank, source):
    ids = sites[rank].split()
    field, owners, url = (
        ("PARCELID", ["OwnerName"], URL)
        if source == "MT"
        else (
            n.w.KEYS[source],
            {"ID": ["OWNER1", "OWNER2"], "WA": [], "ID-Kootenai": ["Name"]}[source],
            n.w.URLS[source],
        )
    )

    def fetch(where="1=1", box=None):
        for a, g in n.w.raw(url, [field] + owners, where, box):
            token = tuple(n.ob.normalize(a[k] or "") for k in owners)
            yield str(a[field]).strip(), g, token if any(token) else None

    where = (
        field
        + " IN ("
        + ",".join(map(repr, ids))
        + ")"
        + (" AND COUNTY_NM='53'" if source == "WA" else "")
    )
    seed = list(fetch(where))
    print(rank, source, len(seed), flush=True)
    assert sorted(i for i, _, _ in seed) == sorted(ids)
    area = sh.union_all([p for _, p, _ in seed])
    fwd = n.w.projector(area.centroid.x)[0]
    lots = {i: (p, t) for i, p, t in seed}
    for i, p, t in fetch(box=area.buffer(0.0001).bounds):
        if area.intersects(p):
            assert i not in lots or p.equals(lots[i][0])
            lots[i] = (p, t)
    blocks = {}
    ledger = {}
    geo = {}
    for i, (p, t) in sorted(lots.items()):
        edges = {
            j: contact(transform(fwd, p), transform(fwd, q))
            for j, q, _ in seed
            if j != i and p.intersects(q)
        }
        block = blocks.setdefault(t, len(blocks) + 1) if t else None
        ledger[i] = dict(block=block, contacts=edges)
        geo[i] = sh.geometry.mapping(p)
    (WORK / f"{rank}-{source}.geo").write_text(json.dumps(geo))
    out = dict(source=url, parents=ids, ledger=ledger)
    (D / f"{rank}-{source}.json").write_text(json.dumps(out, indent=2) + "\n")
    print(
        rank,
        len(ledger),
        [
            i
            for i, v in ledger.items()
            if v["block"] and v["block"] in [ledger[k]["block"] for k in ids]
        ],
        flush=True,
    )


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        for rank in sites:
            for src in (
                ["ID-Kootenai", "ID"] if rank == 21 else ["WA" if rank == 27 else "MT"]
            ):
                if not (D / f"{rank}-{src}.json").exists():
                    try:
                        run(rank, src)
                    except Exception as err:
                        print(
                            rank,
                            type(err).__name__,
                            err.__traceback__.tb_next.tb_lineno,
                            flush=True,
                        )
