"""Discover public Cache parcel viewer layers and inspect metadata only."""

from budget100 import bounded
from public94 import *

BASE = "https://gis.cachecounty.gov/arcgis/rest/services/"


def discover():
    for folder in ["BaseMap", ""]:
        try:
            q = get(BASE + folder, f="json")
            for a in q.get("services", []):
                if "parcel" in a["name"].lower():
                    print(a["name"], a["type"])
            if not folder:
                print(q.get("folders", []))
        except Exception as ex:
            print(status(ex))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        discover()
