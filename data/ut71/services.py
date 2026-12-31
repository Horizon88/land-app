from records import *


def inspect(pair):
    c, url = pair
    try:
        d = retrieve(url, f="json").json()
        print(
            c,
            [
                v["name"]
                for v in d.get("fields", [])
                if re.search("name|own|parcel|address|tax|zone|plat", v["name"], re.I)
            ][:16],
            flush=True,
        )
    except Exception as e:
        print(c, status(e))


if __name__ == "__main__":
    pairs = [
        (c, url + "/0")
        for c in ["Davis", "Tooele", "Wasatch"]
        for name, url in read(W / (c + ".search"))
        if name in [c + " County Parcels", "Parcels"]
    ]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(inspect, pairs))
