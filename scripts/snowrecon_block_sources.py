"""Inspect service field definitions only. No feature queries."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/snowrecon_block_sources.json"
NAME = re.compile(
    r"(?:fee|reference_)?owner(?:_?(?:nm|name|full|line))?[0-9_]*|own_?name",
    re.IGNORECASE,
)


def schema(pair):
    url, scripts = pair
    row = {"service": url, "scripts": sorted(scripts), "fields": None}
    try:
        data = requests.get(url, params={"f": "json"}, timeout=30).json()
        if data.get("fields"):
            row["fields"] = [
                f["name"]
                for f in data["fields"]
                if f.get("type") == "esriFieldTypeString" and NAME.fullmatch(f["name"])
            ]
    except (requests.RequestException, ValueError):
        pass
    return row


def audit():
    services = {}
    for path in sorted((ROOT / "scripts").glob("snowrecon*.py")):
        for url in re.findall(
            r"https://[\w./%-]+/(?:Map|Feature)Server/\d+", path.read_text()
        ):
            if re.search(
                "parcel|cadastr|tax_?lot|landrecords|taxmap|land_record",
                url,
                re.IGNORECASE,
            ):
                services.setdefault(url, set()).add(path.stem)
    with ThreadPoolExecutor(6) as pool:
        data = list(pool.map(schema, sorted(services.items())))
    OUT.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    audit()
