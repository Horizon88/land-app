"""Classify each key from local evidence before any coverage requests."""

from snowrecon_b71_r14_legacy import *
from snowrecon_b71_r7_snow import cells, table
from PIL import Image
from hashlib import sha256
from collections import Counter, defaultdict

D14 = CACHE / "hok-b71-r14"
D14.mkdir(exist_ok=True)


def current(key):
    p = path(key)
    fresh = D14 / p.name
    return fresh if fresh.exists() else p


def info(p):
    if not p.exists():
        assert not p.with_suffix(".error").exists(), p.name
        return ["never requested", None]
    if not p.stat().st_size:
        return ["empty", hashfile(p)]
    with Image.open(p) as image:
        a = np.asarray(image.convert("RGB")).astype("uint32")
        codes = (a[:, :, 0] << 16) + (a[:, :, 1] << 8) + a[:, :, 2]
        count = int((codes == 0x800000).sum())
        return [
            "complete" if not count else "empty" if count == codes.size else "partial",
            hashfile(p),
            count,
        ]


def prepare(k):
    out = T / ("inventory" + k)
    if out.exists():
        return
    rows = [x for x in prev()["rows"] if x["k"] == k and x["reason"] == "native budget"]
    if not rows:
        return
    while not (T / ("parts" + k)).exists():
        time.sleep(4)
    data = {}
    for x in rows:
        h = x["shape"]
        g = geom(x)
        assert v.m.few.c.digest(g) == h and 1 <= len(x["group"]) <= 5
        data[h] = dict(k=k, group=x["group"], keys=v.tilekeys(g), cells=sorted(cells(g)))
    keys = {u: info(path(u)) for u in sorted({u for x in data.values() for u in x["keys"]})}
    write(out, dict(rows=data, keys=keys))
    print(k, len(data), Counter(t[0] for t in keys.values()), flush=True)


if __name__ == "__main__":
    prev()
    codes = list(dict.fromkeys(x["k"] for x in prev()["rows"] if x["reason"] == "native budget"))
    while codes:
        for k in codes[:]:
            if (T / ("parts" + k)).exists():
                prepare(k)
                codes.remove(k)
        if codes:
            time.sleep(4)
