from lane123 import m, meter, requests

urls = [
    "https://services6.arcgis.com/nNlmbJgi2HNg0rPY/arcgis/rest/services/Parcels_Grand_LIR/FeatureServer",
    "https://services9.arcgis.com/2vwSggDpz2EGPF99/arcgis/rest/services/San_Juan_County_parcels/FeatureServer",
    "https://services1.arcgis.com/nSnGtAgSmNZcvEzK/arcgis/rest/services/San_Juan_GP_Parcels/FeatureServer",
]
if __name__ == "__main__":
    with meter.metered():
        for u in urls:
            try:
                l = requests.get(u, params=dict(f="json")).json()["layers"][0]
                d = requests.get(u + "/" + str(l["id"]), params=dict(f="json")).json()
                print(u, l["id"], [x["name"] for x in d["fields"]][:45], flush=True)
            except Exception as e:
                print(type(e).__name__)
