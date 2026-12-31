"""Check direct USGS project inventories when TNM omits legacy tiles."""

from lidar import targets, read, D, W, get, Path, save, ThreadPoolExecutor
import edges, re
from xml.etree import ElementTree as ET

OUT = Path(__file__).parent
WORK = Path(".west/ut72")
WORK.mkdir(exist_ok=True, parents=True)
edges.W = WORK
BASE = "https://prd-tnm.s3.amazonaws.com/"
PREFIX = "StagedProducts/Elevation/1m/Projects/UT"


def listing(prefix, sep=""):
    params = {"list-type": 2, "prefix": prefix, "delimiter": sep}
    while True:
        root = ET.fromstring(get(BASE, params=params).content)
        yield from (
            n.text
            for n in root.findall(
                ".//{*}CommonPrefixes/{*}Prefix" if sep else ".//{*}Contents/{*}Key"
            )
        )
        if root.findtext("{*}IsTruncated") == "false":
            break
        params["continuation-token"] = root.findtext("{*}NextContinuationToken")


def pending():
    return {
        i: k
        for i, k in targets()
        if read(D / "cards.json")[k]["status"] == "pending_lidar"
    }


def catalog():
    projects = list(listing(PREFIX, "/"))

    def collect(project):
        path = WORK / (project.split("/")[-2] + ".list")
        if not path.exists():
            files = [
                s for s in listing(project) if s.lower().endswith((".tif", ".img"))
            ]
            save(path, files)
        return read(path)

    with ThreadPoolExecutor(5) as pool:
        tiles = list(pool.map(collect, projects))
    counts = {p.split("/")[-2]: len(v) for p, v in zip(projects, tiles)}
    matches = {}
    for i, k in pending().items():
        x, b, r, y = read(W / str(i) / "block.info")["bounds"]
        urls = set(read(W / f"{i}.tiles"))
        for group in tiles:
            for key in group:
                m = re.search(r"(?:_12|_meter)_x(\d+)y(\d+)", key, re.I)
                if not m:
                    continue
                a, h = [int(n) * 10000 for n in m.groups()]
                if a < r and a + 10000 > x and h > b and h - 10000 < y:
                    urls.add(BASE + key)
        matches[k] = sorted(urls)
        print(i, len(urls), [s.split("/")[-3] for s in urls])
    save(
        OUT / "inventory.json",
        dict(source=BASE + PREFIX, projects=counts, windows=matches),
    )


if __name__ == "__main__":
    catalog()
