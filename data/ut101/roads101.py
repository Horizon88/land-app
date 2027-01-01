"""Look for mapped support at each crossing without inferring plow service from a road class."""

from refs101 import *


def run():
    path = read(W / "pair/roads/CD-728+CD-729.path")
    out = read(D / "winter.json")
    out["destination"] = path["destination"]
    out["county"] = {}
    lines = [sh.LineString(s["line"]) for s in path["segments"]]
    for service in [
        "Road_Classification_Map",
        "Official_Roads",
        "Roads_in_Summit_County",
    ]:
        url = ROOT + service + "/FeatureServer/0"
        try:
            fields = [v["name"] for v in get(url, f="json")["fields"]]
            winter = [
                k for k in fields if re.search("plow|winter|season|snow", k, re.I)
            ]
            q = query(
                url,
                **spatial(sh.union_all(lines).buffer(0.001)),
                outFields=",".join(winter or [fields[0]]),
                returnGeometry="true"
            )
            shapes = [
                transform(
                    project(4326, 32612), sh.MultiLineString(f["geometry"]["paths"])
                )
                for f in q["features"]
                if f.get("geometry")
            ]
            rows = []
            for s in lines:
                p = transform(project(4326, 32612), s)
                candidates = [g for g in shapes if g.distance(p) <= 12]
                rows.append(
                    dict(
                        features=len(candidates),
                        within_12m_m=sh.union_all(candidates)
                        .buffer(12)
                        .intersection(p)
                        .length,
                    )
                )
            out["county"][service] = dict(url=url, winter_fields=winter, segments=rows)
        except Exception as e:
            out["county"][service] = dict(url=url, status=status(e))
    print(out["county"])
    safe(out)
    write(D / "winter.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
