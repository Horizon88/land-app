"""One metadata-only refresh. Never request features or follow third-party mirrors."""

from pathlib import Path
from refs101 import W, edges, patch, bounded, safe, write, ROOT, status
from inventory109 import D
from datetime import date, datetime, timezone
import re, json, shutil
from summary76 import meter

URL = "https://www.arcgis.com/sharing/rest/search"
CATALOGS = {
    "Summit": ROOT.rstrip("/"),
    "Cache": "https://gis.cachecounty.gov/arcgis/rest/services/BaseMap",
    "Weber": "https://maps.webercountyutah.gov/arcgis/rest/services/gis",
}


def run():
    out = {}
    for county, url in CATALOGS.items():
        row = out[county] = dict(date=str(date.today()), url=url, search=URL)
        try:
            data = edges.get(url, params={"f": "json"}).json()
            row["services"] = [
                v["name"].split("/")[-1]
                for v in data["services"]
                if re.search("parcel|assess|cadastr|taxlot", v["name"], re.I)
            ]
        except Exception as ex:
            row["catalog_error"] = status(ex)
        term = (
            county
            + ' County Utah AND (parcel OR assessor OR taxlot) AND type:"Feature Service"'
        )
        row["query"] = term
        try:
            response = edges.get(
                URL,
                params=dict(
                    q=term, num=100, f="json", sortField="modified", sortOrder="desc"
                ),
            ).json()
            row["total"] = response["total"]
            row["items"] = []
            for v in response["results"]:
                if not re.search("parcel|assess|cadastr|taxlot", v["title"], re.I):
                    continue
                modified = str(
                    datetime.fromtimestamp(v["modified"] / 1000, timezone.utc).date()
                )
                row["items"].append(dict(item=v["id"], modified=modified))
        except Exception as ex:
            row["search_error"] = status(ex)
        print(
            county,
            row.get("services"),
            row.get("catalog_error"),
            row.get("total"),
            row.get("items", [])[:2],
            flush=True,
        )
    inspect_recent(out)


def inspect_recent(out):
    ids = sorted(
        {
            r["item"]
            for v in out.values()
            for r in v["items"]
            if r["modified"] >= "2026-12-31"
        }
    )
    for j in range(0, len(ids), 15):
        query = " OR ".join("id:" + i for i in ids[j : j + 15])
        for item in edges.get(URL, params=dict(q=query, num=100, f="json")).json()[
            "results"
        ]:
            m = re.fullmatch(
                "Utah (Summit|Cache|Weber) County Parcels( LIR)?", item["title"]
            )
            if not m:
                continue
            link = item["url"].rstrip("/")
            if link.endswith(("FeatureServer", "MapServer")):
                link += "/0"
            if not link.startswith("https://services1.arcgis.com/99lidPhWCzftIe9K/"):
                continue
            schema = edges.get(link, params={"f": "json"}).json()
            fields = [x["name"].upper() for x in schema["fields"]]
            result = dict(
                url=link,
                item=item["id"],
                field_count=len(fields),
                entity_field=any(re.search("OWNER|OWNR|OWN_NM", k) for k in fields),
                mailing_field=any(re.search("MAIL|POSTAL|PSTL", k) for k in fields),
            )
            out[m[1]].setdefault("recent_layers", []).append(result)
            print(m[1], result, flush=True)
    safe(out)
    write(D / "sources.json", out)


def finish():
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    m = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) == len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] < 2**30
    )
    print(m)
    write(D / "disk.json", dict(**logs, **m))
    if (
        not (W / "ut109-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
    finish()
