import json
from pathlib import Path
import math

data = Path(__file__).resolve().parents[1] / "data"
audit = json.loads((data / "snowrecon_monte_cristo_access.json").read_text())
site = next(
    r
    for r in json.loads((data / "snowrecon_us_lidar_fsedge_ut.json").read_text())[
        "rows"
    ]
    if r["id"] == audit["site"]
)


def test_chain_and_fragment_accounting():
    assert (
        audit["lidar_end"] == site["metrics"]["private_road"]["route"]["polyline"][-1]
    )
    assert audit["boundary_route_m"] == site["diligence"]["winter_road"]["unverified_m"]
    assert 0 < audit["start_gap_m"] < 5
    ids = {v.split(":")[1] for v in site["lots"]}
    assert len(audit["routes"]) == 2
    for r in audit["routes"]:
        assert r["chain"][0] == 82937 and r["chain"][-1] == 151733
        assert all(h["site"] == (h["parcel"] in ids) for h in r["hits"])
        outside = [h for h in r["hits"] if not h["site"]]
        assert {h["parcel"] for h in outside} == {"17-31-000-0001", "17-30-000-0003"}
        assert len({h["fragment_id"] for h in outside}) == len(outside) == 5
        assert math.isclose(
            sum(h["length_m"] for h in outside), r["off_site_m"], abs_tol=1e-8
        )
        assert math.isclose(
            sum(h["length_m"] for h in r["hits"]), r["length_m"], abs_tol=1e-8
        )
        assert abs(r["duplicate_coverage_m"]) < 1e-8 and abs(r["unmapped_m"]) < 1e-8


def test_no_rights_inferred():
    assert (
        audit["sources"]["parcels"]["params"]["outFields"]
        == "PARCEL_ID,OWN_TYPE,OBJECTID"
    )
    assert audit["priority_segment"]["fields"]["servicestatus"] is None
    assert audit["nearest_post"]["fields"]["LEGEND_NUM"] == 53
    assert all(r["ACCESSCODE"] is None for r in audit["local_roads"])
    for key in (
        "winter_access",
        "land_swap",
        "deed_limits",
        "easement_rights",
        "owner_type",
        "sale_status",
    ):
        assert audit[key] == "unknown"
