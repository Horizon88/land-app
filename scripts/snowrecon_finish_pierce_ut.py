"""Claims-first reachability audit. Stop for calibration if a new DTM appears."""

import hashlib
import time
import requests
import shapely as sh
import snowrecon_wa_north_follow as f

OUT = f.ROOT / "data/snowrecon_us_finish_pierce_ut.json"
DNR = "https://lidarportal.dnr.wa.gov/query"


def header(url, meter):
    with requests.get(
        url, headers={"Range": "bytes=0-16383"}, stream=True, timeout=35
    ) as res:
        res.raise_for_status()
        raw = res.raw.read(16384)
        meter.charge(len(raw))
        if res.status_code != 206 or len(raw) != 16384 or raw[:2] not in (b"II", b"MM"):
            raise ValueError("Missing TIFF range")
        return hashlib.sha256(raw).hexdigest()


def utah():
    claims = f.read(f.CLAIMS)
    gate = f.read(f.UT)
    sites = f.read(f.ROOT / "data/snowrecon_us_lidar_blocks_wywaut.json")["sites"]
    pending = [
        v
        for v in sites.values()
        if v["state"] == "UT"
        and (
            v.get("alt_lidar_available")
            or v["lidar_check"]["status"] == "pending_lidar"
        )
    ]
    rows = []
    for v in sorted(pending, key=lambda s: len(s["measured_lots"])):
        if f.eligible(gate["controls"], v, claims):
            raise RuntimeError("Reserve newly eligible lots before measuring")
        holders = sorted(
            {
                c["lane"]
                for k, c in claims.items()
                if set(k.split("+")).intersection(v["measured_lots"])
            }
        )
        paths = v["alternative_index"]["paths"]
        if not holders or f.BASE in paths:
            raise RuntimeError("Review changed product or claim")
        rows.append(
            dict(
                id=v["measured_id"],
                lots=v["measured_lots"],
                reserved_by=holders,
                products=paths,
                reason="Existing reservation and outside USFS R4 2023 calibration",
                proposed_tier="pending_lidar",
            )
        )
    forest = f.read(f.ROOT / "data/snowrecon_us_lidar_fsedge_ut.json")["rows"]
    layouts = f.read(f.ROOT / "data/snowrecon_fs_edge_ornvut/plan.json")["pending"]
    if any(
        v["proposed_tier"] == "pending_lidar" or v.get("alt_lidar_available")
        for v in forest
    ) or any(
        not v["reason"].startswith("Exact layout unmeasured. 10 m screen:")
        for v in layouts
    ):
        raise RuntimeError("Review forest inventory")
    return dict(
        validated_product=f.BASE if f.accepts(gate["controls"]) else None,
        sites=rows,
        forest_measured=[r["id"] for r in forest],
        excluded_10m_screen_layouts=len(layouts),
        measured_here=[],
    )


def retry():
    f.guard()
    prior = f.read(f.OUT)
    (card,) = f.read(f.WA)["rows"]
    f.claimed(card)
    if (
        prior["site"] != f.UID
        or card["snowrecon_id"] != f.UID
        or card["tier"] != "pending_lidar"
        or prior["lidar_class"] != "pending_retry"
    ):
        raise RuntimeError("Recheck Pierce status")
    inventory = utah()
    (url,) = prior["source"]["products"]
    alt = url.replace(
        "prd-tnm.s3.amazonaws.com/StagedProducts",
        "rockyweb.usgs.gov/vdelivery/Datasets/Staged",
    )
    box = sh.geometry.shape(card["geometry"]).envelope
    m = f.e.Meter()
    attempts = []
    digest = None
    for host in (url, alt, DNR):
        for i in range(3):
            if i:
                time.sleep(2**i)
            f.guard()
            row = dict(url=host, attempt=i + 1)
            try:
                if host == url:
                    info = {}
                    with f.west.prior.gateway(m) as register:
                        grid = f.west.prior.surface(
                            card, [url], register, info, buffer_m=24, private_only=True
                        )
                    if not isinstance(grid, str):
                        raise RuntimeError("Complete grid requires measurement")
                    row.update(error=grid, source=info)
                    if grid == "incomplete coverage" and not digest:
                        digest = header(host, m)
                elif host == alt:
                    signature = header(host, m)
                    if signature != digest:
                        raise RuntimeError("Inspect distinct USGS product")
                    row.update(
                        header=signature,
                        error="Same tile and TIFF header, incomplete extent",
                    )
                else:
                    with requests.post(
                        host,
                        data={"geojson": sh.to_geojson(sh.set_precision(box, 0.0001))},
                        stream=True,
                        timeout=35,
                    ) as res:
                        row["http"] = res.status_code
                        res.raise_for_status()
                        raise RuntimeError(
                            "DNR reachable. Require three paired route controls before any site use"
                        )
            except (requests.RequestException, ValueError, OSError) as err:
                row.update(error=str(err)[:300])
            attempts.append(row)
    f.save(
        OUT,
        dict(
            site=f.UID,
            status="unreachable",
            proposed_tier="pending_lidar",
            attempts=attempts,
            header_sha256=digest,
            dnr_gate="untested, no DTM used",
            utah=inventory,
            meter=dict(vars(m), limit=2**31, end=f.guard()),
        ),
    )


if __name__ == "__main__":
    retry()
