"""Scope and public parcel indicators. Never save identifiers for surveys."""

from collect import TRIO, RANK, BW, WORK, read, t, sh, guarded
from affiliation import sites, query, PICKS
from pathlib import Path
import datetime

D = Path(__file__).parent
DAY = datetime.date.today().isoformat()
BASE = "7d12026f7a91306067d5f041a2173b19adf1f2a1"
RANKS = [
    "W2-MT-06025623101010000",
    "MT-24AF4791F228FF97",
    "MT-924D30CBB728E855",
    "CW-MT-49025807301010000",
    "MB-43169519101010000-43169530101010000",
]
SITES = {k: sites[k] for k in [TRIO, RANK, *RANKS, BW]}
SWEET = list(dict.fromkeys(sites[TRIO] + sites[RANK]))
IDS = list(dict.fromkeys(sum(SITES.values(), [])))


def value(x):
    return (
        "unknown"
        if x is None
        else "zero" if x == 0 else "positive" if x > 0 else "negative"
    )


def survey():
    data = {}
    for batch in (SWEET, IDS[len(SWEET) :]):
        for f in query(
            where="PARCELID IN (" + ",".join(map(repr, batch)) + ")",
            outFields="PARCELID,CertificateOfSurvey,Subdivision,TotalBuildingValue,TotalLandValue",
            returnGeometry="false",
        )["features"]:
            a = f["attributes"]
            flags = [
                bool((a[k] or "").strip())
                for k in ("CertificateOfSurvey", "Subdivision")
            ]
            data[a["PARCELID"]] = dict(
                cadastral_cos_subdivision="present" if any(flags) else None,
                cos=flags[0],
                subdivision=flags[1],
                building=value(a["TotalBuildingValue"]),
                land=value(a["TotalLandValue"]),
            )
    assert set(data) == set(IDS)
    t.save(D / "survey.json", dict(date=DAY, source=t.DNRC, lots=data))


if __name__ == "__main__":
    survey()
