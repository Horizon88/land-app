from refs101 import *

items = [
    "d24657a2950a4760941fde86d0b57d56",
    "a05920b99e544ed2b68175fe1451d664",
    "d3802c5103554ad59a680434bc9ab800",
    "2959cc0a81804ad48d6f3bd52eb7e278",
    "cc7f7ce5dda2400dad321372f39f5b0a",
    "7978b31e1b4d49f2a6f88f6e0adb2405",
    "93eeeecc80ac458895b481f0deabd46d",
    "648888e465b94f3a8300b1fc0e5b3850",
    "e97243cd1f594076966be6be8ef7d1bf",
]


def probe(i):
    try:
        d = get("https://www.arcgis.com/sharing/rest/content/items/" + i, f="json")
        url = d["url"]
        a = get(url, f="json")
        if a.get("layers"):
            url += "/" + str(a["layers"][0]["id"])
            a = get(url, f="json")
        fields = [
            v["name"]
            for v in a["fields"]
            if re.search(
                "OWNER|ADDRESS|MAIL|ZIP|CITY|STATE|TAX_ID|SERIAL|PARCEL",
                v["name"],
                re.I,
            )
        ]
        print(i[:6], d["extent"], urlsplit(url).hostname, fields, flush=True)
        return dict(item=i, url=url, fields=fields)
    except Exception as e:
        return dict(item=i, status=status(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded), ThreadPoolExecutor(
        4
    ) as pool:
        write(W / "other", list(pool.map(probe, items)))
