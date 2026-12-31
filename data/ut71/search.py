from edges import *


def find(c):
    d = get(
        "https://www.arcgis.com/sharing/rest/search",
        params=dict(
            q=f'title:"{c}" AND (title:parcel* OR title:zoning) AND type:"Feature Service" AND Utah',
            num=60,
            f="json",
        ),
    ).json()
    out = [
        (a["title"], a.get("url"))
        for a in d["results"]
        if a.get("url") and "99lidPhWCzftIe9K" not in a["url"]
    ]
    save(W / (c + ".search"), out)


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool:
        list(
            pool.map(
                find,
                [
                    "Davis",
                    "Tooele",
                    "Salt Lake",
                    "Rich",
                    "Morgan",
                    "Cache",
                    "Wasatch",
                    "Duchesne",
                    "Weber",
                    "Summit",
                ],
            )
        )
