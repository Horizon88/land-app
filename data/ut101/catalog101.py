"""Only inspect public field schemas."""

from retry100 import *


def probe(k):
    u = ROOT + k + "/FeatureServer"
    try:
        for v in get(u, f="json")["layers"][:3]:
            cols = [x["name"] for x in get(u + "/" + str(v["id"]), f="json")["fields"]]
            print(
                k,
                v["id"],
                (
                    cols
                    if "Road" in k
                    else [
                        c
                        for c in cols
                        if re.search(
                            "OWNER|MAIL|SERIAL|ZIP|ADDRESS|CITY|STATE|PARCELID", c, re.I
                        )
                    ]
                ),
                flush=True,
            )
    except Exception as ex:
        print(k, status(ex))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded), ThreadPoolExecutor(
        4
    ) as pool:
        list(
            pool.map(
                probe,
                [
                    "Parcels_for_Affordable_Housing",
                    "Parcels_for_Affordable_Housing_Weighted",
                    "Vacant_Parcels",
                    "Roads",
                    "Official_Roads",
                    "Road_Classification_Map",
                    "Roads_in_Summit_County",
                ],
            )
        )
