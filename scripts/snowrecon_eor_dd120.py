"""Only aggregate record tests leave memory. No raw responses on disk."""

import snowrecon_eor120 as src
from snowrecon_eor_native120 import *
from snowrecon_dd_mt import classify
from snowrecon_easement_wa import NCED
from pathlib import Path

permit = "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer"


def compare():
    keys = read(D / "ranking.json")[:15]
    lots = set(j for k in keys for j in k.split("-"))
    ids = sorted({k for k, v in read(W / "41001")})
    codes = {ids[int(k[1:]) - 1]: k for k in lots}
    assert all(re.fullmatch("[0-9A-Z]+", x) for x in codes)
    v = get(
        CUR + "/query",
        "Baker club and mailing comparison",
        dict(
            f="json",
            outFields="GISKEY,OWNER,CONTRACTBU,ADDLINE_1,ADDLINE_2,CITYSTATE,ZIP,ZONE_1,AVLAND,AVIMP",
            where="GISKEY IN (" + ",".join(map(repr, codes)) + ")",
            returnGeometry="false",
        ),
        True,
    )
    assert not v.get("exceededTransferLimit")
    out = {}
    values = {}
    op = re.compile(
        r"\b(ski|resort|club|anthony lakes|mountain resort|alpine|skiing|village|subdivision|condominium|golf|ferguson ridge|wallowa lake tramway)\b",
        re.I,
    )
    for x in v["features"]:
        a = x["attributes"]
        k = codes[a["GISKEY"]]
        assert k not in out
        values[k] = normalize(a["OWNER"])
        out[k] = dict(
            record_class=classify(a["OWNER"]),
            entity_trigger=bool(
                op.search(str(a["OWNER"]) + " " + str(a["CONTRACTBU"]))
            ),
            mail_trigger=bool(
                op.search(
                    " ".join(str(a[q]) for q in ("ADDLINE_1", "ADDLINE_2", "CITYSTATE"))
                )
            ),
            zone_trigger=bool(op.search(str(a["ZONE_1"]))),
            zone_present=bool(a["ZONE_1"]),
            mail_present=bool(a["ADDLINE_1"]),
            **identity(a["OWNER"], a["AVIMP"], a["AVLAND"])[1],
        )
    assert set(out) == lots and all(values.values())
    assert all(len({values[j] for j in k.split("-")}) == 1 for k in keys)
    save(D / "comparison.json", out)


def overlays():
    from pyproj import CRS

    archive = fs.mt.CACHE / "wa-west/OR.zip"
    info, _, g, _ = fs.pyogrio.raw.read(
        f"/vsizip/{archive}/PADUS4_0_StateOR.gdb",
        layer="PADUS4_0Easement_State_OR",
        columns=[],
    )
    assert CRS(info["crs"]).to_epsg() == 5070
    g = sh.STRtree(sh.make_valid(sh.from_wkb(g)))
    rows = read(D / "ranking.json")[:15]
    polys = {k: sh.union_all([landmap("41001")[j] for j in k.split("-")]) for k in rows}
    area = sh.union_all(list(polys.values())).envelope
    with patch.object(e, "W", W):
        idx, raw = e.operating_index()
    out = {
        k: dict(
            pad_easement_m2=p.intersection(fs.clip(g, p.envelope.buffer(10))).area,
            operating_min_m=p.distance(idx.geometries[idx.nearest(p)]),
        )
        for k, p in polys.items()
    }
    for kind, url in [("permits", permit), ("NCED", NCED)]:
        try:
            if kind == "permits":
                layers = get(url, kind, dict(f="json"))["layers"]
                assert len(layers) == 1
                url += "/" + str(layers[0]["id"])
            bbox = transform(
                fs.ll, area.buffer(25000 if kind == "permits" else 50)
            ).bounds
            v = get(
                url + "/query",
                kind,
                dict(
                    f="geojson",
                    where="1=1",
                    geometryType="esriGeometryEnvelope",
                    geometry=",".join(map(str, bbox)),
                    inSR=4326,
                    outSR=5070,
                    spatialRel="esriSpatialRelIntersects",
                    returnGeometry="true",
                ),
            )
            assert not v.get("exceededTransferLimit")
            geos = [
                sh.make_valid(sh.geometry.shape(x["geometry"])) for x in v["features"]
            ]
            for k, p in polys.items():
                out[k][kind] = dict(
                    url=url,
                    hits=len(geos),
                    area_m2=p.intersection(sh.union_all(geos)).area,
                    nearest_m=min((q.distance(p) for q in geos), default=None),
                )
        except (
            AssertionError,
            KeyError,
            requests.RequestException,
            RuntimeError,
        ) as ex:
            for k in out:
                out[k][kind] = dict(url=url, unresolved=type(ex).__name__)
    save(D / "overlay.json", out)


if __name__ == "__main__":
    if not (D / "comparison.json").exists():
        compare()
    overlays()
