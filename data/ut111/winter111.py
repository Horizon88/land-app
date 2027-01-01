from source111 import *
from snowrecon_lot_flags import PLOW


def run():
    old = read("data/ut101/winter.json")
    checks = {}
    for key in [SUMMIT, CACHE]:
        line = sh.LineString(
            read("data/ut110/stops.json")[key]["supported"]["connector"]
        )
        urls = {
            "UDOT": read("data/ut94/review.json")["pair"]["checks"]["winter"][
                "terminal"
            ]["source"][:-6]
        }
        if key == CACHE:
            urls.update({"county " + str(j): PLOW + str(j) for j in [1, 2]})
        else:
            urls.update({k: v["url"] for k, v in old["county"].items()})
        rows = checks[key] = {}
        for name, u in urls.items():
            try:
                meta = edges.get(u, params={"f": "json"}).json()
                col = next(
                    f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID"
                )
                fs = query(
                    u,
                    col,
                    "1=1",
                    True,
                    geometryType="esriGeometryEnvelope",
                    geometry=",".join(map(str, line.buffer(15).bounds)),
                    inSR=32612,
                    outSR=32612,
                )
                geom = sh.union_all(
                    [
                        sh.MultiLineString(f["geometry"]["paths"])
                        for f in fs
                        if f.get("geometry")
                    ]
                )
                rows[name] = dict(
                    url=u,
                    near_m=line.intersection(geom.buffer(12)).length,
                    features=len(fs),
                    winter="unknown",
                )
            except Exception as e:
                rows[name] = dict(url=u, error=error(e), winter="unknown")
    write(D / "winter.json", checks)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
