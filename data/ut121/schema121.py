from lane121 import *
import requests

urls = [
    "https://maps.sevier.utah.gov/server/rest/services/ParcelsTaxData/FeatureServer",
    "https://services.arcgis.com/xGNWaeXY0POVazgT/arcgis/rest/services/Iron_Parcels_2023_VIEW/FeatureServer",
    "https://services7.arcgis.com/6SeiY3frfJkPeW5n/arcgis/rest/services/Brian_Head_Parcels_2022/FeatureServer",
    "https://services7.arcgis.com/l2BIXyqwNP1AZou5/arcgis/rest/services/Parcels_Tyler/FeatureServer",
    "https://services2.arcgis.com/jP6gDjVSyLWdfrAN/arcgis/rest/services/GarfieldParcels/FeatureServer",
]
if __name__ == "__main__":
    with meter.metered():
        for u in urls:
            try:
                a = requests.get(u, params={"f": "json"}).json()
                i = a["layers"][0]["id"]
                print(u, i, str(a.get("fullExtent"))[:95], flush=True)
                print(
                    [
                        f["name"]
                        for f in requests.get(
                            u + "/" + str(i), params={"f": "json"}
                        ).json()["fields"]
                    ][:55],
                    flush=True,
                )
            except Exception as e:
                print(type(e).__name__)
