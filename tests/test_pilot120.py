import json, sys
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_pilot120 as m
    from check_snowrecon_story import safe
    from snowrecon_dossiers import records, location_for
    from snowrecon_jeff_lpc import gate


def read(k):
    return m.read(m.D / (k + ".json"))


def test_recovery():
    rows = read("finds")
    assert set(rows) == {
        k
        for r in m.read(m.old.D / "extensions.json").values()
        for k, v in r["extensions"].items()
        if v["status"] in ("floor_via_extension", "floor_sensitive")
    }
    assert len(rows) == 4
    for k, v in rows.items():
        z = v["measurement"]
        assert not v["lead"] and len(v["travel"]) == 7
        if k.startswith("4011"):
            assert (
                z["return_m"] == 482.558837890625
                and z["vertical_m"] == 804.4054647218741
            )
            assert v["rule10"] == "unresolved"
            continue
        assert v["status"] == "floor_sensitive" and v["fit"]["n"] == 5
        assert v["fit"]["floor_m"] is None and not v["discretion"]
        assert "stops" not in v and "days" not in z and "vertical_m" not in z
        trial = v["sensitivity"]
        assert trial["fit"]["n"] == 6 and trial["fit"]["floor_m"] == 2195.7998660534745
        (route,) = v["route_lots"]
        assert route == "18049628101010000"
        g = m.sh.geometry.shape(read("outlines")[route])
        with patch.object(m.old.gate.sl, "fetch", m.old.cached):
            fit = m.a.gate.site_fit(g)
            assert fit["floor_m"] is None and fit["n"] == 5
            assert (
                m.old.station_rows(fit["lat"], fit["lon"])[5]["km"] == 60.85702729575488
            )
        line = m.a.transform(m.q.edge.xy, m.sh.LineString(z["line"]))
        for lot in v["lots"]:
            poly = m.a.transform(
                m.q.edge.xy, m.sh.geometry.shape(read("outlines")[lot])
            )
            assert round(line.intersection(poly).length, 2) == (
                423.44 if lot == route else 0
            )

        assert z["missing"] == 0 and z["cat_clear"] and z["return_line_clear"]
        assert v["exposure"]["area_m2"] == 10694
        assert (
            trial["stops"]["above_within"] == 2
            and trial["stops"]["best"]["floor_margin_m"] > 0
        )
        assert trial["stops"]["best"]["drop_m"] == z["return_m"] == 150.232666015625
        assert v["native_roles"]["18049620101010000"] == "capacity_lot"
        t = read("roles")[k]["18049620101010000"]
        assert (
            t["remaining_fit"]["n"] == 5
            and t["capacity_delta"] > 2.65
            and t["return_on_lot_m"] == 0
        )
        for i in v["lots"]:
            assert (
                v["rule10"][i]["land"] == "unresolved"
                and read("dd")["lots"][i]["neighbours"]
            )
            assert all(
                max(b["width_m"], b["depth_m"]) <= 5 for b in v["boundary"][i].values()
            )


def test_seven():
    rows = read("ranks")
    assert list(map(int, rows)) == [538, 540, 559, 578, 597, 603, 626]
    for k, v in rows.items():
        assert not v["lead"] and len(v["travel"]) == 7
        if v["fit"]["n"] == 5:
            assert (
                v["status"] == "no_valid_product"
                and v["valid"] == 0
                and "measurement" not in v
            )
            continue
        assert v["status"] == "measured" and v["grid"]["missing"] == 0
        assert all(x["resolution_m"] == 1 and not x["different"] for x in v["identity"])
        assert v["stops"]["qualifying"] == 0 and not v["discretion"]
    assert rows["603"]["stops"]["longest"]["floor_margin_m"] < 0


def test_pilot():
    rows = read("kenai")
    assert rows.keys() == m.select().keys() and len(rows) == 2
    assert (
        gate([1] * 14, [0.5])
        and not gate([1] * 14, [])
        and not gate([1] * 14, [0.5001])
    )
    for k, v in rows.items():
        assert v["method"] == "laz_463_pilot" and v["category"] == "Private"
        assert (
            v["proxy"]["relief_m"] >= 150
            and v["fit"]["n"] >= 6
            and v["fit"]["r2"] >= 0.4
        )
        assert not any(x["same"] for x in v["neighbors"])
        assert (
            not v["native_products"]
            and not v["gate"]
            and not v["solver_run"]
            and not v["lead"]
        )
        assert v["deleted"] and len(v["travel"]) == 7 and "measurement" not in v
        if "tile" in v:
            assert v["classification"] == 2 and v["sampled"] == 14 * 441
            assert v["supported"] == sum(n > 0 for n in v["support"])
            assert not gate(v["support"], []) and v["max_error_m"] is None
        else:
            assert "429" in v["reason"] and v["supported"] is None


def test_meter_and_map():
    log = [json.loads(line) for line in (m.D / "disk.jsonl").read_text().splitlines()]
    for region, n in [("MT", 1), ("AK", 2)]:
        assert (
            0 < sum(r["bytes"] for r in log if r.get("region") == region) <= n * m.GiB
        )
    assert all(r["free"] >= 6 * m.GiB for r in log if "kind" in r)
    assert all(r["after"]["free"] >= 5 * m.GiB for r in log if "stage" in r)
    assert sum(
        v["tile"]["bytes"] for v in read("kenai").values() if "tile" in v
    ) == sum(r["bytes"] for r in log if r.get("kind") == "LAZ")
    for p in m.D.glob("*.json"):
        safe(m.read(p))
    archive = m.read(m.US.parent / "dossiers/us-pilot120.json")
    assert len(archive) == len(read("map")) == 13
    for (_, v), row in zip(records("pilot120", "+map"), archive):
        assert location_for("pilot120", v, None) == row["geometry"]
