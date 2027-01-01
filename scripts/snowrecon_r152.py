"""Deconflict whole-lot footprints before terrain work."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr152")
from snowrecon_r151_native import *
import snowrecon_r151_native as native
from multiprocessing import get_context
from snowrecon_r151 import pinned
import re

R4 = "0beb1cbc9bb305bbc1140a0b603d1a7bf9261cbc"
R5 = "118a4a56d1bf33723ac8d99bdca593186b854065"
SCOPE152 = Path("scripts/snowrecon_r152_scope.json")


def inputs():
    T.mkdir(exist_ok=True, mode=0o700)
    for tag in ["", "_ledger", "_census"]:
        (T / ("r4" + tag)).write_bytes(
            pinned(R4, "docs/snowrecon_hok_b71_r4" + tag + ".json")
        )
    # Published version of the local freeze has identical bytes.
    (T / "r5").write_bytes(
        pinned(
            "7e018d77cc7cb8b0c486e09f2ead1457bf5a733c",
            "scripts/snowrecon_hok_b71_r5_scope.json",
        )
    )
    for name, sha in read(SCOPE152)["inputs"].items():
        assert digest(T / name) == sha


def parse_one(code):
    if (T / ("geom" + code)).exists():
        return
    belt.guard()
    hit = archive(code)
    if not hit:
        return
    f, pin = hit
    assert digest(f) == pin["sha256"] and f.stat().st_size == pin["bytes"]
    raw = list(few.b.whole_lots(r.v.fringe.stream(f)))
    arr = np.array([g for g, p in raw], object)
    ids = [
        hashlib.sha256(w).hexdigest()
        for w in sh.to_wkb(
            sh.normalize(sh.transform(arr, lambda a: np.round(a, 6))), byte_order=1
        )
    ]
    if ids:
        assert ids[0] == few.c.digest(arr[0])
    save("geom" + code, dict(zip(ids, arr)))
    print(code, len(ids), flush=True)


def prep():
    inputs()
    c = read(T / "r4_census")
    p = read(OUT)
    codes = list(
        dict.fromkeys(
            [c["labels"][c["groups"][i][0]] for i in (6304, 13679)]
            + [x["towns"][0] for x in p["rows"] if not x.get("reason")]
            + list(set(c["labels"]))
        )
    )
    print(codes, flush=True)
    with get_context("fork").Pool(3) as pool:
        pool.map(parse_one, codes, chunksize=1)


if __name__ == "__main__":
    prep()


def freeze152():
    import snowrecon_r151 as prior

    c, l, v = [read(T / k) for k in ("r4_census", "r4_ledger", "r5")]

    def members(i):
        return [c["ids"][j] for j in c["groups"][int(i)]]

    skip = json.dumps({"ids": []}).encode()
    with patch.object(
        prior,
        "pinned",
        lambda ref, path: skip if path == prior.CENSUS else pinned(ref, path),
    ):
        held = prior.exclusions()[0]
    held.update(read(OUT)["lots"])
    held.update(h for i in l["rows"] for h in members(i))
    # Reserve all lane-5 contact/access hashes in addition to its sites.
    lane = set(sum(v["sites"].values(), []))
    # Replay the committed hash reservation without reading another builder's scratch.
    lane.update(read(SCOPE152)["lane5"])
    held.update(lane)

    def gain(i):
        return max([x["gain_m"] for x in l["cacheOnlyFits"][i].get("lines", [])] or [0])

    seq = l["deferred"]
    order = sorted(seq, key=lambda i: -gain(i) if i in l["cacheOnlyFits"] else 1)
    assert len(set(order)) == 2024 and set(seq) | set(l["rows"]) == set(c["queue"])
    # Keep the pre-push conservative fallback around both site footprints.
    ring = set()
    for i in ["6304", "13679"]:
        for key in c["rows"][i]["keys"]:
            _, x, y = map(int, key.split("/"))
            ring.update(f"17/{x+a}/{y+b}" for a in (-1, 0, 1) for b in (-1, 0, 1))
    blocked = {}
    for i in order:
        h = set(members(i)) & held
        if h:
            blocked[i] = sorted(h)
        elif ring.intersection(c["rows"][i]["keys"]):
            blocked[i] = "lane 5 enlarged ring"
    hashes = sorted(h for i in order if i not in blocked for h in members(i))
    assert not held.intersection(hashes)
    print(len(blocked), len(hashes), len(lane))
    dump(
        SCOPE152,
        dict(
            r4=R4,
            r5=R5,
            inputs={k: digest(T / k) for k in ("r4", "r4_ledger", "r4_census", "r5")},
            lane5=sorted(lane),
            blocked=blocked,
            order=order,
            scope=hashlib.sha256("".join(hashes).encode()).hexdigest(),
            count=len(hashes),
            intersection=[],
        ),
    )
