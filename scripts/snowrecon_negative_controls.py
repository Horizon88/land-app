"""Diagnostic comparison towns. GHCN IDs selected before reading SNODAS."""

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import snowrecon_core as core
import snowrecon_us_gates as us

OUT = us.ROOT / "data/snowrecon_us_negative_controls.json"
STATIONS = (
    "USC00240075",
    "USC00241938",
    "USC00106152",
    "USC00109950",
    "USC00482415",
    "USC00480540",
    "USC00356750",
    "USC00351897",
    "USC00452007",
    "USC00262570",
    "USC00266791",
)
META = "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt"
SERIES = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/{}.dly"


def queries():
    for state in ("MT", "ID", "WY", "NV"):
        yield (
            state,
            f'[out:json][timeout:60];area["ISO3166-2"="US-{state}"][admin_level=4]->.s;(way["disused:landuse"="winter_sports"](area.s);way["abandoned:landuse"="winter_sports"](area.s););out geom;',
        )
    for tag in ("abandoned", "disused"):
        yield (
            "OR WA",
            f'[out:json][timeout:25];way["{tag}:landuse"="winter_sports"](41.9,-125,49.1,-116.4);out geom;',
        )


def station(line, cache):
    key = line[:11]
    elev = float(line[31:37])
    path = us.sl.CACHE / key
    with patch.object(us.sl, "CACHE", path.parent if path.exists() else cache):
        series = us.sl.ghcn((key, elev))
    metric = us.sl.metric(series)
    if (
        not metric
        or min(metric["years"]) < 2014
        or metric["snow_days"] >= us.D_STAR / 4
    ):
        raise ValueError(key)
    days = series[2]
    seasons = []
    for y in metric["years"]:
        values = [v for d, v in days.items() if d.year + (d.month >= 7) == y]
        assert len(values) == (date(y, 7, 1) - date(y - 1, 7, 1)).days
        seasons.append(
            {
                "end": y,
                "observed": len(values),
                "snow_days": sum(v >= 50 for v in values),
                "max_mm": round(max(values) * 10),
            }
        )
    return {
        "diagnostic": True,
        "station_id": key,
        "state": line[38:40],
        "name": line[41:71].strip(),
        "lat": float(line[12:20]),
        "lon": float(line[21:30]),
        "elev_m": elev,
        "reason": "Town COOP station averaging below one quarter of D* in ten complete seasons.",
        "source": SERIES.format(key),
        "station_record": line[:71].rstrip(),
        "snow_days": metric["snow_days"],
        "seasons": seasons,
    }


def build(cache):
    lines = {
        line[:11]: line
        for line in us.sl.fetch("stations", META).splitlines()
        if line[:11] in STATIONS
    }
    controls = [station(lines[k], cache) for k in STATIONS]
    checks = []
    for region, q in queries():
        response = core.overpass(q, cache=cache / "osm", max_age=None)
        if response["elements"]:
            raise ValueError("New OSM results require polygon and closure verification")
        checks.append(
            {
                "region": region,
                "query": q,
                "as_of": response["osm3s"]["timestamp_osm_base"],
                "ways": [],
            }
        )
    return {
        "diagnostic": True,
        "controls": controls,
        "metadata": META,
        "D_star": us.D_STAR,
        "method": "Selected town stations, not a random sample. Mean annual days with quality-accepted SNWD >= 500 mm over the ten latest complete July–June seasons through 2026, earliest end year 2014. The same stations may contribute to R2, so its results are not independent.",
        "osm": {
            "source": "© OpenStreetMap contributors, ODbL via Overpass",
            "checks": checks,
            "note": "No matching ways in the queried areas. Missing lifecycle tags cannot establish absence of closed ski areas.",
        },
    }


if __name__ == "__main__":
    import sys

    OUT.write_text(json.dumps(build(Path(sys.argv[1])), indent=2) + "\n")
