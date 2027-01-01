"""Extract a fresh Chubu window for the new starts, without changing the shared network."""

from snowrecon_b71_r18_roads import *
import snowrecon_b71_r10_dossier as region


def rebuild18():
    zone = sh.union_all(
        [
            geom15("15225", q)
            for q in read(B / "jobs")
            if q["k"] == "15225" and read(B / ("new" + q["shape"]))["verdict"] == "road pending"
        ]
    )
    with patch.object(region, "T", B / "chubu"):
        region.T.mkdir(exist_ok=True)
        region.extract(zone)


if __name__ == "__main__":
    rebuild18()


def numbers(k):
    file = base.verified(census()["towns"][k]["file"])
    assert hashfile(file) == ledger()["archives"][k]
    records = {}
    chunk = []

    def flush():
        records.update(zip(ids([p for p, _ in chunk]), [n for _, n in chunk]))
        chunk.clear()

    for p, props in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(file)):
        chunk.append((p, props["地番"]))
        if len(chunk) == 5000:
            flush()
    if chunk:
        flush()
    write(B / ("labels" + k), records)
