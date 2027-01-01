from public94 import *
from union90 import SERVICE
from datetime import datetime, timezone


def check(q):
    d = get(
        "https://www.arcgis.com/sharing/rest/search",
        q=q + ' AND type:"Feature Service"',
        num=100,
        f="json",
    )
    print(
        q,
        [
            (
                i["title"],
                i["id"],
                datetime.fromtimestamp(i["modified"] / 1000, timezone.utc)
                .date()
                .isoformat(),
            )
            for i in d["results"]
            if re.search("parcel|cadastr", i["title"], re.I)
        ][:10],
        flush=True,
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        3
    ) as pool:
        d = get(SERVICE, f="json")
        print(d.get("editingInfo"), d.get("description", "")[:320], flush=True)
        list(
            pool.map(
                check,
                [
                    "Nevada statewide parcels",
                    "Elko Nevada parcels",
                    "Lander Nevada parcels",
                    "Nye Nevada parcels",
                    "Humboldt Nevada parcels",
                ],
            )
        )
