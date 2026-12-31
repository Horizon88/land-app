from follow import *

url = "https://elevation.alaska.gov/"


def dggs():
    g = read(Path(".west/mask70/AK-blocks"))["lots"]
    ll = grid.project(3338, 4326)
    area = transform(ll, sh.union_all([shape(v) for v in g.values()]).buffer(5))
    result = dict(host=url, footprints=len(g))
    try:
        envelope_hits = edges.get(
            url + "query.json",
            method="POST",
            data=dict(geojson=json.dumps(sh.geometry.mapping(area.envelope))),
        ).json()
        hits = edges.get(
            url + "query.json",
            method="POST",
            data=dict(geojson=json.dumps(sh.geometry.mapping(area))),
        ).json()
        projects = edges.get(url + "project.json").json()
        lidar = {p["ID"] for p in projects if p["category"] == "lidar"}
        result.update(
            envelope_dtm=[
                h["project_id"]
                for h in envelope_hits
                if h["project_id"] in lidar and h["dataset_name"] == "DTM"
            ],
            hits=len(hits),
            dtm=[
                h["project_id"]
                for h in hits
                if h["project_id"] in lidar and h["dataset_name"] == "DTM"
            ],
        )
    except Exception as e:
        result["error"] = status(e)
    save(D / "dggs.json", result)


if __name__ == "__main__":
    dggs()
