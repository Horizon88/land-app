from sources97 import *


def find(c):
    d = get(
        "https://www.arcgis.com/sharing/rest/search",
        q=c + ' AND (parcel OR assessor OR cadastral) AND type:"Feature Service"',
        num=100,
        f="json",
    )
    result = []
    for a in d["results"]:
        if not re.search("parcel|assessor|cadast", a["title"], re.I) or not a.get(
            "extent"
        ):
            continue
        (x, y), (r, t) = a["extent"]
        if r < -120.2 or x > -114 or y > 42.2 or t < 36:
            continue
        result.append(
            dict(
                item=a["id"],
                modified=datetime.fromtimestamp(a["modified"] / 1000, timezone.utc)
                .date()
                .isoformat(),
                extent=a["extent"],
                url=a["url"],
            )
        )
        print(
            c,
            a["id"][:6],
            a["title"][:40],
            a["extent"],
            result[-1]["modified"],
            a["url"][:58],
            flush=True,
        )
    return result


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        write(
            W / "nvitems", {c: find(c) for c in ["Lander", "Nye", "Elko", "Humboldt"]}
        )
