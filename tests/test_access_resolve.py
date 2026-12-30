"""Offline coverage for the six follow-up sites."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import requests

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_access_resolve as r

a = r.a


def test_requests_and_weakest_segment():
    drafts = {p.name: p.read_text() for p in r.DRAFT.glob("*.md")}
    referenced = set()
    for k in a.TOP:
        d = a.read(a.filename(k))
        w = d["winter_road_evidence"]
        assert w["status"] == a.weakest(w["segments"])
        assert "Unsent records draft" in a.card(k, d)
        for j, s in enumerate(w["segments"], 1):
            if s["winter"] == "unknown" or s["access_status"] != "public_road":
                referenced.update(s["drafts"])
                section = (
                    drafts[s["drafts"][0]].split("## " + k + "\n")[1].split("## ")[0]
                )
                assert f"| {j} |" in section
            if "itd_screen" in s:
                assert 0 <= s["itd_screen"]["within_15m"] <= s["length_m"] + 0.05
        legal = d["legal_access"]
        for serial, ev in legal.get("grant_review", {}).items():
            referenced.add(ev["draft"])
            assert ev["holder_class"] == "unknown"
            assert serial in drafts[ev["draft"]]
            assert legal["cases"][serial]["third_party_use"] == "terms_not_public"
    assert len(referenced) == 7
    for name in referenced:
        text = drafts[name]
        assert text.startswith(r.HEADER)
        assert not re.search(r"@|\d{3}[-. ]\d{3}[-. ]\d{4}|Dear |Mr\.|Mrs\.|Ms\.", text)
        assert text.count("Requester") == 1


def test_reciprocal_map_not_instrument():
    d = a.read(a.filename(a.BEN))
    ev = d["legal_access"]["grant_review"]["IDID105932189"]
    assert ev["object_id"] == 52895
    assert ev["effective"] == ev["expiry"] == "unknown"
    assert ev["disposition_date_utc"] == "1985-07-30"
    assert {k for k, n in ev["plss_overlap_m2"].items() if n >= 1} == {
        f"ID080460N0010E0SN{i:02d}0" for i in (4, 8, 9, 17)
    }
    assert d["winter_road_evidence"]["status"] == "unknown"


def test_no_network_send(tmp_path):
    def fake_get(url, params, timeout):
        assert url.endswith("/query") and url.startswith(
            (
                "https://gisp.itd.idaho.gov/",
                "https://gis.blm.gov/",
                "https://nlsdbpubgis.blm.gov/",
            )
        )
        fields = params["outFields"].split(",")
        assert set(fields) <= {
            "OBJECTID",
            "LRI_Jurisdiction_Primary",
            "CSE_NR",
            "CSE_TYPE_NR",
            "BLM_PROD",
            "CSE_DISP",
            "CSE_DISP_DT",
            "FRSTDIVID",
        }
        from unittest.mock import Mock

        result = Mock()
        result.json.return_value = {
            "features": [
                {
                    "properties": dict.fromkeys(fields),
                    "geometry": {"type": "Point", "coordinates": [0, 0]},
                }
            ]
        }
        return result

    with (
        patch.object(requests, "get", side_effect=fake_get),
        patch.object(
            requests.sessions.Session, "send", side_effect=AssertionError
        ) as send,
        patch.object(requests, "post", side_effect=AssertionError) as post,
    ):
        r.fetch(tmp_path)
        send.assert_not_called()
        post.assert_not_called()
