"""Metadata probes only. Never write response bodies or follow redirects."""

import datetime as dt
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

D = Path("docs/snowrecon_us/elko117")
W = Path(os.getenv("SNOW_NEIGHBOUR_WORK", "/dev/null"))
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"


def load(name):
    return json.loads(Path("data", name + ".json").read_bytes())


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")


def log():
    return json.loads((W / "log").read_bytes()) if (W / "log").exists() else []


def allowed(history, key, ak):
    return not history or (
        ak
        and key.startswith("TNM ")
        and len(history) == 1
        and history[0]["http"] in [504, "timeout"]
    )


def attempt(key, url, params=None, ak=False):
    if url != TNM and (
        params not in (None, {"f": "json"}) or url.rstrip("/").endswith("/query")
    ):
        raise ValueError("Only single-page or schema probes")
    records = log()
    history = [r for r in records if r["source"] == key]
    if not allowed(history, key, ak):
        return None, None
    free = (
        int(
            subprocess.check_output(["df", "-k", "/"], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )
    cap = min(
        4000000,
        int(0.3 * 2**30) - sum(r["bytes"] for r in records),
        50000000 - sum(r["bytes"] for r in records if r["ak"]),
    )
    if free < 6 * 2**30 or cap <= 0:
        raise RuntimeError("Transfer paused")
    r = {
        "source": key,
        "url": url if key != "Elko assessor" else url.rsplit("/", 1)[0] + "/[parcel]",
        "ak": ak,
        "free": free,
        "utc": dt.datetime.now(dt.timezone.utc).isoformat(),  # noqa: UP017
        "bytes": 0,
        "http": "interrupted",
    }
    records.append(r)
    save(W / "log", records)
    body = None
    try:
        with requests.get(
            url, params=params, timeout=45, allow_redirects=False, stream=True
        ) as res:
            r["http"] = res.status_code
            buf = res.raw.read(cap, decode_content=True)
            r["bytes"] = len(buf)
            if res.status_code == 200 and len(buf) < cap:
                body = buf
    except requests.Timeout:
        r["http"] = "timeout"
    except requests.RequestException:
        r["http"] = "network error"
    finally:
        save(W / "log", records)
    print(key, r["http"], r["bytes"], flush=True)
    return records, body


def present(node):
    if not node:
        return "unknown"
    text = node.get_text(" ", strip=True).upper()
    return (
        "unknown"
        if text in {"", "PRIVATE", "REDACTED", "WITHHELD", "UNKNOWN"}
        else "yes"
    )


def schema(key, url, ak=False, html=False):
    records, body = attempt(key, url, None if html else {"f": "json"}, ak)
    if not records:
        return
    r = records[-1]
    r.update(
        identity="unknown",
        mailing="unknown",
        classification="unknown",
        terms="bulk permission unknown",
        bulk=False,
        permitted_pattern=None,
    )
    if body and html:
        page = BeautifulSoup(body, "html.parser")

        if key == "Elko assessor":
            r.update(historical_identity="yes", historical_mailing="yes")
            node = page.select_one("div.ownership > div")
            if node:
                mail = node.find("p")
                r["mailing"] = present(mail)
                if mail:
                    mail.decompose()
                r["identity"] = present(node)
            r["method"] = "ownership section"
        else:
            r.update(identity="no", mailing="no", classification="no")
    elif body:
        obj = json.loads(body)
        if "fields" in obj:
            fields = [f["name"].upper() for f in obj["fields"]]

            r.update(
                identity="no", mailing="no", classification="no", fields=len(fields)
            )
            if "GENOWN" in fields or "OWN_TYPE_1" in fields:
                r["classification"] = "yes"
            if {"OWNER_NAME", "OWNER_1", "OWNER"} & set(fields):
                r["identity"] = "yes"
            if "MAILING_ADDRESS" in fields:
                r["mailing"] = "yes"
            if "OWNER_ADDRESS" in fields:
                r["mailing"] = "unknown"

    save(W / "log", records)


def nv():
    sources = load("snowrecon_us_overlap105/operating")["ownership"]
    sample = load("snowrecon_us_wy103/blocks")["held"][0].split("|")[-1]
    schema(
        "Elko assessor", "https://elko-search.gsacorp.io/parcel/00" + sample, html=True
    )
    for key in ["county geometry", "open GIS", "ndwr"]:
        schema(key, sources[key]["url"])
    schema("Nevada taxation", "https://tax.nv.gov/", html=True)
    schema("Nevada lands GIS", "https://lands.nv.gov/gis-mapping-data", html=True)


def centres():
    rows = json.loads(gzip.decompress(Path("data/gate76d/kenai.json.gz").read_bytes()))
    sites = load("snowrecon_us_ak64/floors")["sites"]
    return {
        "kenai": [(v["fit"]["lon"], v["fit"]["lat"]) for v in rows.values()],
        **{
            k: [v["centroid"] for i, v in sites.items() if i.split("-")[1] == k.upper()]
            for k in ("matsu", "anchorage")
        },
    }


def bounds(points):
    x, y = zip(*points)
    return [min(x), min(y), max(x), max(y)]


def ak():
    sources = load("snowrecon_ak_blocks/sources")
    for k in ("kenai", "matsu", "anchorage"):
        schema(k, sources[k]["url"], True)
    for k, points in centres().items():
        for label, dataset in [
            ("DEM", "Digital Elevation Model (DEM) 1 meter"),
            ("LPC", "Lidar Point Cloud (LPC)"),
        ]:
            key = f"TNM {k} {label}"
            params = {
                "bbox": ",".join(map(str, bounds(points))),
                "datasets": dataset,
                "max": 100,
                "outputFormat": "JSON",
            }
            for _ in range(2):
                records, body = attempt(key, TNM, params, True)
                if not records:
                    break
                r = records[-1]
                if body:
                    obj = json.loads(body)
                    if not obj.get("errors") and "total" in obj:
                        r.update(
                            total=obj["total"],
                            examples=[v["title"] for v in obj["items"][:2]],
                        )
                        print(r["total"], r["examples"])
                    save(W / "log", records)


def land_control(*, inside=False, operator_permit=False):
    # A permit authorizes an activity. It is never proof of land control.
    if inside:
        return "resort or club land"
    return "operator permit only" if operator_permit else "unresolved"


def can_group(r):
    return (
        all(r.get(k) == "yes" for k in ("identity", "mailing"))
        and r.get("permitted_pattern") is True
    )


def corners():
    held = load("snowrecon_us_wy103/blocks")["held"]
    source = load("snowrecon_us_wy103/corners")
    audit = load("snowrecon_us_overlap105/NV-diff")
    out = []
    for i, k in enumerate(held, 1):
        row = source[k]
        v = audit["671:" + k]
        assert row["ownership"] == "ownership_unverified" and not row["candidate"]
        f = row["fit"]
        out.append(
            {
                "index": i,
                "region": k.split("|")[0],
                "status": row["ownership"],
                "reason": "closed_by_access",
                "candidate": False,
                "discretion": False,
                "prior_floor": f["status"],
                "centroid": [f["lon"],f["lat"]],
                "n": f["n"],
                "r2": f["r2"],
                "floor_m": f["floor_m"],
                "prior_overlap_review": v["after"],
                "public_depth_m": v["depth_m"][k],
                "public_width_m": v["width_m"][k],
                "archived_return_m": v.get("native_return_m"),
                "archived_result": v.get("native_result"),
                "travel": row["getting_there_km"],
                "edges": sum(n["shared_m"] > 0 for n in row["neighbors"]),
                "contacts": len(row["neighbors"]),
                "built_on": row["built_on"],
                "high_value": row["high_value"],
                "rule10": land_control(),
                "nf_operator_permit": "unknown",
            }
        )
    return out


def available(native, stations, parcel):
    return (
        "ready_for_screen"
        if native == stations == parcel == "yes"
        else "closed_by_data"
    )


def windows(records):
    from collections import Counter

    import shapely as sh
    import snowrecon_search_gate2 as gate

    by = {r["source"]: r for r in records}
    result = []
    cached = list(
        json.loads(
            gzip.decompress(Path("data/gate76d/kenai.json.gz").read_bytes())
        ).values()
    )
    for k, points in centres().items():
        counts = []
        for i, point in enumerate(points):
            fit = gate.site_fit(sh.Point(point))
            if k == "kenai":
                assert fit == cached[i]["fit"]
            counts.append(fit["n"])
        dem = by[f"TNM {k} DEM"]
        lpc = by[f"TNM {k} LPC"]
        parcel = by[k]["classification"]
        native = "unknown" if "total" not in dem else ("yes" if dem["total"] else "no")
        stations = "yes" if min(counts) >= 6 else "no" if max(counts) < 6 else "mixed"
        result.append(
            {
                "window": k,
                "bbox": bounds(points),
                "date": dem["utc"][:10],
                "centres": len(points),
                "counts": counts,
                "histogram": Counter(counts),
                "has_1m_native": native,
                "dem": dem.get("total"),
                "lpc": lpc.get("total"),
                "stations": stations,
                "parcel_class_source": parcel,
                "status": available(native, stations, parcel),
            }
        )
    return result


def publish():
    import snowrecon_dossiers

    records = log()
    assert json.loads((W / "cal.log").read_text().splitlines()[-1]) == load(
        "s2p90/control"
    )
    assert len([r for r in records if r["source"] == "Elko assessor"]) == 1
    assert all(r["free"] >= 6 * 2**30 for r in records)
    assert (
        sum(r["bytes"] for r in records) < 0.3 * 2**30
        and sum(r["bytes"] for r in records if r["ak"]) < 50000000
    )
    assert not any(can_group(r) and not r["ak"] for r in records)
    assert all("http" in r and r["http"] != "interrupted" for r in records)
    D.mkdir(exist_ok=True)
    save(D / "sources.json", records)
    save(D / "corners.json", corners())
    save(D / "windows.json", windows(records))
    save(
        D / "meter.json",
        {
            "date": records[0]["utc"][:10],
            "requests": len(records),
            "total_bytes": sum(r["bytes"] for r in records),
            "ak_bytes": sum(r["bytes"] for r in records if r["ak"]),
            "minimum_free": min(r["free"] for r in records),
            "lidar_bytes": 0,
        },
    )

    snowrecon_dossiers.install(D / "index.html")


if __name__ == "__main__":
    for stage in sys.argv[1:]:
        {"nv": nv, "ak": ak, "publish": publish}[stage]()
