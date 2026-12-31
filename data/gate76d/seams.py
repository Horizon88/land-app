"""Look beyond the TNM envelopes for legacy zone 11 NV project tiles."""

from follow import *
from xml.etree import ElementTree
import re

BASE = "https://prd-tnm.s3.amazonaws.com/"


def listing(prefix, delimiter=""):
    params = {"list-type": 2, "prefix": prefix, "delimiter": delimiter}
    while True:
        r = ElementTree.fromstring(edges.get(BASE, params=params).content)
        yield from (
            a.text
            for a in r.findall(
                ".//{*}CommonPrefixes/{*}Prefix"
                if delimiter
                else ".//{*}Contents/{*}Key"
            )
        )
        if r.findtext("{*}IsTruncated") == "false":
            break
        params["continuation-token"] = r.findtext("{*}NextContinuationToken")


def main():
    result = {}

    def find(prefix):
        try:
            return [
                BASE + key
                for key in listing(prefix)
                if re.search(r"(?:_11|_meter)_x66y455.*\.tif$", key, re.I)
            ]
        except Exception as e:
            return dict(error=status(e))

    projects = list(listing("StagedProducts/Elevation/1m/Projects/NV", "/"))
    with ThreadPoolExecutor(3) as pool:
        for p, v in zip(projects, pool.map(find, projects)):
            result[p] = v
    save(D / "seams.json", result)


if __name__ == "__main__":
    main()
