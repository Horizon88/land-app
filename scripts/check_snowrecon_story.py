"""Audit the reviewed story inputs, links and every derived card without network."""

from datetime import date
import hashlib
import re
from urllib.parse import urlsplit
import snowrecon_story as story
from snowrecon_inputs import ROOT, STORY, STORY_FACTS

# Review all free text (including resort labels) and evidence before updating.
REVIEWED = "2fb9d5ae4aad5d32b1434d2b13f9845df919739d1017d77bc57461e7fc333a4d"


def reviewed_digest():
    h = hashlib.sha256()
    images = sorted((ROOT / "docs/evidence/site_story").iterdir())
    assert len(images) == 6 and all(p.suffix == ".png" for p in images)
    paths = [
        ROOT / "scripts" / ("snowrecon_story_" + f + ".json") for f in ("gazetteer", "wind", "sources")
    ]
    paths.extend(ROOT / f for f in STORY_FACTS if (ROOT / f).exists())
    for path in paths + [ROOT / "docs/snowrecon_story.js", *images]:
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def safe(obj):
    """Closed output via byte rebuild plus independent contact/owner checks."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if (
                re.search(
                    r"^(?:owner|seller|operator|contact|address|phone|email|person|name_full)(?:$|_)",
                    k,
                    re.I,
                )
                and k != "owner_type"
            ):
                raise ValueError("Private field")
            if (
                k == "owner_type"
                and (v.get("value", "unknown") if isinstance(v, dict) else v) not in story.OWNERS
            ):
                raise ValueError("Owner class")
            safe(v)
    elif isinstance(obj, list):
        for item in obj:
            safe(item)
    elif isinstance(obj, str) and re.search(
        r"所有者|氏名|登記名義|住所|[\w.+-]+@[\w.-]+\.[a-z]+|\b\d{3}[- ]\d{3}[- ]\d{4}\b|\b\d+ [\w ]+ (?:Street|Road|Avenue)\b",
        obj,
        re.I,
    ):
        raise ValueError("Contact or street location")


def check():
    assert reviewed_digest() == REVIEWED, "Unreviewed source or render"
    data = story.build()
    if (ROOT / STORY).read_text() != story.encode(data):
        raise ValueError("Stale or unreviewed story data")
    safe(data)
    for s in data["sources"].values():
        assert 200 <= s["status"] < 400 and urlsplit(s["url"]).scheme == "https"
        date.fromisoformat(s["retrieved"])
        assert re.fullmatch("[0-9a-f]{64}", s["sha256"])
    for row in list(data["plots"].values()) + [r for v in data["variants"].values() for r in v.values()]:
        assert set(row["sources"]) <= data["sources"].keys()
        for name, allowed in [("operating", ("operating",)), ("former", ("abandoned", "disused"))]:
            match = row[name]
            assert data["areas"][match["id"]]["status"] in allowed
            assert ("inside" in match) != ("km" in match)
        if row["aspect"]:
            a = row["aspect"]
            assert 0 <= a["degrees"] < 360 and 0 <= a["share"] <= 100 and a["cells"] > 0
    assert len(data["plots"]["HON-010"]["nomugi"]["history_note"]) <= 140
    print("Plot Swipe stories checked", len(data["plots"]), len(data["variants"]))


if __name__ == "__main__":
    check()
