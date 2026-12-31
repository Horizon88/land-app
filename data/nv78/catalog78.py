from catalog72 import listing, BASE
from native78 import *

edges.W = W


def scan(prefix):
    f = W / (prefix.split("/")[-2] + ".list")
    if not f.exists():
        write(f, [k for k in listing(prefix) if k.endswith(".tif")])


def products(s, p):
    folder = W if s == "NV" else Path(".west/ut72")
    for f in sorted(folder.glob(s + "*.list")):
        for key in read(f):
            m = re.search(r"(?:_1[12]|_meter)_x(\d+)y(\d+)", key, re.I)
            if m:
                x, y = [int(a) * 10000 for a in m.groups()]
                if p.buffer(75).intersects(sh.box(x, y - 10000, x + 10000, y)):
                    yield BASE + key


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(scan, read("data/gate76d/seams.json")))
