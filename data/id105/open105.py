"""Public geometry discovery. No requests to blocked county hosts."""

from idaho105 import *
from source102 import state
from datetime import date


def run():
    for c in ["Butte", "Lemhi"]:
        q = api(state, where=f"County='{c}'", returnCountOnly="true")
        print(c, "state", q["count"], flush=True)
        sources = {}
        for term in [f"{c} County Idaho parcels", f"{c} Idaho cadastral"]:
            result = edges.get(
                "https://www.arcgis.com/sharing/rest/search",
                params=dict(q=term + ' AND type:"Feature Service"', num=100, f="json"),
            ).json()
            for f in result.get("results", []):
                if not f.get("url") or "utility.arcgis.com" in f["url"]:
                    continue
                if c.lower() in f["title"].lower() or "idaho" in f["title"].lower():
                    if (
                        f["url"].startswith("https://services")
                        and ".arcgis.com/" in f["url"]
                    ):
                        sources[f["url"]] = f["id"]
        alt = read(US / "id95/sources.json")["counties"]["Custer"]["url"].rsplit(
            "/", 1
        )[0]
        layers = edges.get(alt, params={"f": "json"}).json()["layers"]
        matches = [v["id"] for v in layers if c in v["name"]]
        print(c, len(sources), matches, flush=True)
        write(
            W / (c + ".catalog"),
            dict(
                date=str(date.today()),
                state=state,
                count=q["count"],
                catalog=alt,
                matching_layers=matches,
                search_items=list(sources.values()),
            ),
        )
        for u in sources:
            print(u.split("/services/")[-1][:90], flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
