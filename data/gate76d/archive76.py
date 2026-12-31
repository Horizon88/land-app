"""Fallback to the direct USGS product inventory archived for #562."""

from native76 import *
import re


def archived(p):
    urls = set()
    for f in Path(".west/ut72").glob("UT*.list"):
        for key in read(f):
            m = re.search(r"(?:_12|_meter)_x(\d+)y(\d+)", key)
            if not m:
                continue
            x, y = [int(a) * 10000 for a in m.groups()]
            if sh.box(x, y - 10000, x + 10000, y).intersects(p.buffer(65)):
                urls.add("https://prd-tnm.s3.amazonaws.com/" + key)
    return sorted(urls, key=lambda a: ("one_meter" in a, a))


def resolve():
    w = setup(2)
    intersect.WORK = lots.WORK = native.WORK = lidar.W = w
    rows = read(D / "2-lots.json.gz")
    results = read(D / "2-native.json")
    for key, v in results.items():
        if v.get("error") != "HTTP 504":
            continue
        k = key[3:]
        f = lots.stem("UT", k).with_suffix(".lidar")
        f.rename(f.with_suffix(".second"))
        with patch.object(native, "products", archived):
            native.run([k])
        results[key] = dict(read(f), catalog_errors=["HTTP 504", "HTTP 504"])
        rows[key]["result"] = results[key]["status"]
    save(D / "2-native.json", results)
    win.dump(D / "2-lots.json.gz", rows)


if __name__ == "__main__":
    resolve()
