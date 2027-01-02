from run120 import m, metered, requests
import re


def discover():
    for c in ["Duchesne", "Daggett", "Uintah"]:
        items = requests.get(
            "https://www.arcgis.com/sharing/rest/search",
            params=dict(
                q=f'"{c}" AND (parcel OR parcels OR cadastral) AND type:"Feature Service"',
                num=100,
                f="json",
            ),
        ).json()["results"]
        for a in items:
            u = (a.get("url") or "").rstrip("/")
            if not u.startswith("https://") or "99lidPhWCzftIe9K" in u:
                continue
            if not re.search(
                "Duchesne_County___Parcels|Daggett_County_Parcels_Public_App_View|TaxParcelService|Uintah_County_Parcels|Parcel_Uintah|UintahParcels",
                u,
                re.I,
            ):
                continue
            try:
                v = requests.get(u, params=dict(f="json")).json()
                for l in v.get("layers", [None]):
                    path = u if not l else u + "/" + str(l["id"])
                    q = v if not l else requests.get(path, params=dict(f="json")).json()
                    cols = [
                        x["name"]
                        for x in q.get("fields", [])
                        if re.search(
                            "own|mail|name|parcel|tax|addr|zip|city|state|serial|account",
                            x["name"],
                            re.I,
                        )
                    ]
                    print(c, path, cols[:28], flush=True)
            except Exception as e:
                print(c, type(e).__name__)


if __name__ == "__main__":
    with metered():
        discover()
