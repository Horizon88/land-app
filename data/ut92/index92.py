"""UGRC private land inventory. Use only parcel identifiers and geometry."""

from ruby92 import *
import next85
from layers import call
from intersect import areas

groups = next85.GROUPS
counties = list(dict.fromkeys(sum(groups.values(), [])))
jobs = [r for r in read("data/gate74d/UT-queue.json.gz") if r["area"] in counties]


def index(c):
    f = W / (c + ".ids")
    if f.exists():
        return
    try:
        d = edges.query(c, where="OWN_TYPE = 'Private'", returnIdsOnly="true")
        write(f, sorted(d["objectIds"] or []))
        print(c, len(read(f)), flush=True)
    except Exception as e:
        print(c, status(e), flush=True)


def layer(k):
    f = W / (k + ".ids")
    if f.exists():
        return
    ids = call("state", where="agency = " + repr(k), returnIdsOnly="true")["objectIds"]
    write(f, sorted(ids or []))
    print(k, len(read(f)), flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        4
    ) as pool:
        list(pool.map(index, counties))
        list(pool.map(layer, ["Private", "SITLA"]))
