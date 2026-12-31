"""Read-only catalog queries. No terrain acquisition on a failed floor."""

import requests, json
from unittest.mock import patch
import collect
from collect import guarded, WORK
from floor64 import D, read, save, rows
import shapely as sh
from shapely.geometry import shape, mapping

TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"
PORTAL = "https://elevation.alaska.gov/"
DGGS = "https://geoportal.dggs.dnr.alaska.gov/arcgis/rest/services/elevation"


def query():
    for b in ["kenai", "matsu"]:
        p = shape(rows(b)[0]["geometry"])
        path = WORK / b
        if not path.exists():
            r = guarded(
                TNM,
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, p.bounds)),
                    outputFormat="JSON",
                    max=500,
                ),
                timeout=35,
            )
            r.raise_for_status()
            save(path, r.json())
        try:
            with patch.object(collect, "GET", requests.post):
                r = guarded(
                    PORTAL + "query.json",
                    data={"geojson": json.dumps(mapping(p.envelope))},
                    timeout=40,
                )
            print(b, r.status_code, len(r.content))
            r.raise_for_status()
            save(WORK / (b + ".query"), r.json())
        except requests.RequestException as exc:
            save(
                WORK / (b + ".query"),
                {
                    "error": type(exc).__name__,
                    "status": getattr(exc.response, "status_code", None),
                },
            )


def equivalent(controls):
    return len({c["id"] for c in controls}) >= 2 and all(
        abs(c["vertical_delta_m"]) <= 0.5
        and abs(c["return_delta_m"]) <= 0.5
        and c["steep_unchanged"]
        for c in controls
    )


def build():
    out = {}
    projects = read(WORK / "projects")
    for b in ["kenai", "matsu"]:
        r = rows(b)[0]
        tnm = read(WORK / b)
        assert not tnm["errors"] and tnm["total"] == 0
        hits = read(WORK / (b + ".query"))
        lidar = [p["ID"] for p in projects if p["category"] == "lidar"]
        dtms = [
            h for h in hits if h["project_id"] in lidar and h["dataset_name"] == "DTM"
        ]
        coverage = {}
        if dtms:
            for k, g in zip(r["parcel"].split(" + "), r["parcels"]):
                with patch.object(collect, "GET", requests.post):
                    resp = guarded(
                        PORTAL + "query.json",
                        data={"geojson": json.dumps(mapping(shape(g).envelope))},
                        timeout=45,
                    )
                resp.raise_for_status()
                coverage[k] = [
                    v["dataset_id"]
                    for v in resp.json()
                    if v["dataset_id"] in [w["dataset_id"] for w in dtms]
                ]
        assert {x["dataset_id"] for x in dtms} == ({77} if b == "matsu" else set())
        out[b] = dict(
            site=r["snowrecon_id"],
            tnm=TNM,
            products=0,
            pixel_identity="no native tiles",
            portal=PORTAL + "query.json",
            login_required=False,
            catalog=PORTAL + "project.json",
            datasets=hits,
            lidar_dtm=dtms,
            lot_envelope_hits=coverage,
            coverage=(
                "no DTM footprint"
                if not dtms
                else "DTM 77 in the 77049 envelope only, pixel coverage and spacing unverified"
            ),
            controls=[],
            accepted=equivalent([]),
            status="no_1m_source",
            reason=(
                "No 3DEP 1 m product. DGGS returned IfSAR and Arctic DEM only."
                if not dtms
                else "No 3DEP 1 m product. DGGS Matsu 2011 DTM 77 has no verified pixel identity or two independent controls. Metadata 193 is for point clouds. No mosaic without R0."
            ),
        )
    save(D / "ladder.json", out)


if __name__ == "__main__":
    if not (WORK / "projects").exists():
        r = guarded(PORTAL + "project.json", timeout=35)
        r.raise_for_status()
        save(WORK / "projects", r.json())
    query()
    build()
