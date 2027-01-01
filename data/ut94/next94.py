"""One budget ledger per run. Only #641 pending cores are eligible."""

from windows94 import *
import select92, lots92, native92
from retry92 import retry


def freeze(run):
    dest = W / run
    dest.mkdir()
    for k in ("root", "df", "before", "bytes"):
        (W / k).rename(dest / k)
    (W / "bytes").write_text("0")


def continuation():
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        6
    ) as pool:
        for groupname in list(groups)[1:]:
            work = [
                jobs[a["index"]]
                for a in pending
                if a["group"] == groupname and not tile(jobs[a["index"]]).exists()
            ]
            if not work:
                continue
            if groupname == list(groups)[2] and not (W / "north").exists():
                freeze("north")
            if groupname == list(groups)[3] and not (W / "plateau").exists():
                freeze("plateau")
            list(pool.map(fetch94, work))
            if groupname != list(groups)[1]:
                failed = [
                    r
                    for r in work
                    if not tile(r).exists() and tile(r).with_suffix(".error").exists()
                ]
                list(pool.map(fetch94, failed))
            if (W / "stop").exists():
                break


def rank():
    used = select92.earlier() | set(old["lots"])
    with patch.object(select92, "earlier", lambda: used), patch.object(
        lots92, "earlier", lambda: used
    ):
        select92.select()
        geo = lots92.geos()
        assert not set(geo) & set(old["lots"])
        if not geo:
            return
        with patch.object(edges.requests, "request", checked):
            lots92.checks(geo)
            lots92.extension(geo)
            # Preserve the #641 hold for counties without an accessible assessor.
            lots92.flags()
            native92.options()
            chosen = read(W / "chosen")[:10]
            write(W / "chosen", chosen)
            native92.measure_new()
            retry()


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        continuation()
    else:
        rank()
