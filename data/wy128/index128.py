from products128 import *
from xml.etree import ElementTree as ET
from pyproj import Transformer

url = "https://prd-tnm.s3.amazonaws.com/"


def listing(prefix, delimiter=""):
    opts = {"list-type": 2, "prefix": prefix, "delimiter": delimiter}
    while True:
        with run.live():
            root = ET.fromstring(requests.get(url, params=opts).content)
        yield from (
            x.text
            for x in root.findall(
                ".//{*}CommonPrefixes/{*}Prefix"
                if delimiter
                else ".//{*}Contents/{*}Key"
            )
        )
        if root.findtext("{*}IsTruncated") == "false":
            break
        opts["continuation-token"] = root.findtext("{*}NextContinuationToken")


def index():
    folders = list(listing("StagedProducts/Elevation/1m/Projects/WY", "/"))
    print(folders, flush=True)
    (m.W / "folders").write_text(json.dumps(folders))


if __name__ == "__main__":
    index()


def discover():
    pool = []
    for folder in read(m.W / "folders"):
        if not any(
            s in folder
            for s in [
                "North_Converse",
                "Southwest",
                "Yellowstone",
                "SouthCentral",
                "GrandTeton",
            ]
        ):
            continue
        pool.extend(p for p in listing(folder + "TIFF/") if p.endswith(".tif"))
        print(folder, len(pool), flush=True)
        (m.W / "pool").write_text(json.dumps(pool))
    data = {}
    qualified = read(m.W / "qualified")
    for k, v in load("selection").items():
        if v["status"] != "native":
            continue
        g = transform(
            Transformer.from_crs(5070, 32612, always_xy=True).transform,
            sh.from_wkb(qualified[k]),
        ).buffer(65)
        data[k] = []
        for p in pool:
            match = re.search(r"(?:1M_12|one_meter)_x(\d+)y(\d+)", p)
            if not match:
                continue
            x, y = [int(t) * 10000 for t in match.groups()]
            if g.intersects(sh.box(x, y - 10000, x + 10000, y)):
                data[k].append(url + p)
        print(k, len(data[k]), flush=True)
    m.save("products", data)
