"""Snapshot replay. Never serialize subdivision names or survey references."""

from affiliation import query, PICKS, read, t, guarded
from pathlib import Path
from urllib.parse import urlsplit
import datetime

D = Path(__file__).parent
prior = read(D.parent / "snowrecon_us_mt_cadastral/match.json")
hub = "https://usfs.hub.arcgis.com/api/search/v1/collections/dataset/items"


def hosted(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname not in (
        None,
        "apps.fs.usda.gov",
        "data.fs.usda.gov",
    )


def exclude(plat, link, distance, match):
    return (plat and link) or (distance is not None and distance <= 5) or match


def catalog():
    searches = {}
    found = set()
    for term in [
        "ski",
        "ski area",
        "special use permit",
        "recreation special use",
        "SUDS",
        "special uses",
    ]:
        r = guarded(hub, params={"q": term, "limit": 100}, timeout=45).json()
        searches[term] = r["numberMatched"]
        found.update(x["id"] for x in r["features"])
    items = []
    for i, reason in [
        ("879d44eec473439b833347e6228f226b", "resort points only"),
        ("23ec6f18d68b491488b1dc0c6e53c8d0", "approximate boundaries in Utah"),
        ("0caa1bcebde34cb887bbcd772e309f17", "California proposals"),
        ("8830797e2f0b48ddaea40a708a1a73c1", "California proposals"),
        ("f88a763c97c34a88b157dcd7b5ede887", "Alaska prospectus"),
    ]:
        assert i in found
        a = guarded(
            "https://www.arcgis.com/sharing/rest/content/items/" + i,
            params={"f": "json"},
            timeout=30,
        ).json()
        items.append(
            dict(
                id=i,
                title=a["title"],
                organization="USDA Forest Service",
                updated=datetime.datetime.utcfromtimestamp(a["modified"] / 1000)
                .date()
                .isoformat(),
                url=a["url"],
                off_EDW=hosted(a["url"]),
                excluded=reason,
            )
        )
    t.save(
        D / "hub.json",
        dict(
            date=t.DAY,
            catalog=hub,
            searches=searches,
            reviewed=items,
            result="not_hosted_off_EDW",
        ),
    )


def lots():
    ids = list(prior["lots"])
    fs = query(
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,Subdivision,CertificateOfSurvey",
        returnGeometry="false",
    )["features"]
    out = {}
    for f in fs:
        a = f["attributes"]
        i = a["PARCELID"]
        plat = bool((a["Subdivision"] or "").strip())
        if plat:
            raise ValueError(
                "New subdivision requires cohort and polygon review before publication"
            )
        match = prior["lots"][i]["cadastral_affiliation"].startswith("match")
        out[i] = dict(
            subdivision="field_null",
            survey_present=bool(a["CertificateOfSurvey"]),
            parcels=None,
            built_share_pct=None,
            median_acres=None,
            subdivision_link=None,
            inside=None,
            nearest_m=None,
            within_5m=None,
            outcome=(
                "not a lead: resort or club land"
                if exclude(plat, False, None, match)
                else "unresolved"
            ),
        )
    assert set(ids) == set(out)
    t.save(
        D / "montana.json",
        dict(
            source=t.DNRC,
            date=t.DAY,
            lots=out,
            boundary="unresolved (EDW timeout)",
            remaining=[
                "recorded plat confirmation",
                "operating permit and private club boundaries",
                "officers and parent affiliations",
            ],
            layouts={
                k: (
                    "not a lead: resort or club land"
                    if any(out[i]["outcome"].startswith("not a lead") for i in ids)
                    else "unresolved"
                )
                for k, ids in prior["sites"].items()
            },
        ),
    )


if __name__ == "__main__":
    lots()
    catalog()
