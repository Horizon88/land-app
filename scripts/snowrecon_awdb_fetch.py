"""Manual runner only. Fetch public NRCS daily SNWD, never station registries."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
AK = ROOT / "data/snowrecon_us_ak_snowfit.json"
END = 2026
URL = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data"
# No same-state USS station within 1.5 km in the AK-0 inventory snapshot.
MISSING = {
    "NV": (549, 750, 1272, 1310, 1350, 2170),
    "MT": (1190, 1286, 1287, 1311, 1312, 1322),
    "WY": (807, 1358),
    "OR": (1314,),
    "WA": (1126, 1319, 1338, 1345),
    "ID": (1299, 1305, 1306, 1347, 1354),
}
# Preselected using GHCN completeness only, before reading any AWDB observations.
CONTROLS = {
    "1110:NV:SNTL": "USS0015N11S",
    "1111:NV:SNTL": "USS0015N09S",
    "1136:NV:SNTL": "USS0016H07S",
    "1137:NV:SNTL": "USS0015K04S",
    "1008:MT:SNTL": "USS0010C22S",
    "311:MT:SNTL": "USS0015A08S",
    "313:MT:SNTL": "USS0013C44S",
    "1081:ID:SNTL": "USS0017B06S",
    "1142:ID:SNTL": "USS0015C05S",
    "2029:ID:SNTL": "USS0016F08S",
}


def targets():
    roles = {f"{i}:{state}:SNTL": "gap" for state, ids in MISSING.items() for i in ids}
    roles.update(dict.fromkeys(CONTROLS, "control"))
    for s in json.loads(AK.read_bytes())["stations"]:
        if s["role"] == "SNTL":
            roles[s["id"]] = "ak_control" if s["ghcn_id"] else "ak_gap"
    if not all(re.fullmatch(r"[0-9]+:[A-Z]{2}:SNTL", k) for k in roles):
        raise ValueError("Unexpected station triplet")
    return roles


def filename(key):
    return key.replace(":", "_") + ".json"


def validate(key, raw):
    data = json.loads(raw)
    if len(data) != 1 or data[0]["stationTriplet"] != key:
        raise ValueError("wrong or missing station")
    series = data[0]["data"]
    if not series or not all(
        s["stationElement"]["elementCode"] == "SNWD"
        and s["stationElement"].get("durationName", "DAILY") == "DAILY"
        and isinstance(s["values"], list)
        for s in series
    ):
        raise ValueError("unexpected element")
    return data


def request(key, out):
    url = f"{URL}?stationTriplets={key}&elements=SNWD&duration=DAILY&beginDate=1900-01-01&endDate={END}-06-30"
    try:
        raw = subprocess.check_output(
            [
                "curl",
                "-fsS",
                "--retry",
                "1",
                "--max-time",
                "45",
                "--connect-timeout",
                "10",
                "--max-filesize",
                "2000000",
                url,
            ],
            stderr=subprocess.PIPE,
        )
        validate(key, raw)
    except subprocess.CalledProcessError as exc:
        return {"error": f"curl_{exc.returncode}"}
    except (ValueError, IndexError, KeyError, TypeError):
        return {"error": "invalid_or_empty_response"}
    (out / filename(key)).write_bytes(raw)
    return dict(sha256=sha256(raw).hexdigest(), bytes=len(raw))


def listed(path):
    rows = json.loads(path.read_bytes())
    roles = {row["id"]: row["role"] for row in rows}
    if (
        not roles
        or [row["id"] for row in rows] != sorted(roles)
        or any(
            not re.fullmatch(r"[0-9]+:(?:CO|ID|MT|NV|OR|UT|WA|WY|AK):SNTL", k)
            or role not in {"gap", "control", "ak_gap", "ak_control"}
            or (":AK:" in k) != role.startswith("ak_")
            for k, role in roles.items()
        )
    ):
        raise ValueError("Invalid station list")
    return roles


def main(out, path=None):
    out.mkdir(parents=True, exist_ok=False)
    run = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/attempts/{os.environ['GITHUB_RUN_ATTEMPT']}"
    roles = listed(path) if path else targets()
    with ThreadPoolExecutor(3) as pool:
        entries = dict(zip(roles, pool.map(lambda k: request(k, out), roles)))
    result = dict(
        run_url=run, commit=os.environ["GITHUB_SHA"], end=END, entries=entries
    )
    (out / "manifest.json").write_text(
        json.dumps(result, sort_keys=True, indent=2) + "\n"
    )
    print(
        run,
        len(entries),
        "requested",
        sum("sha256" in e for e in entries.values()),
        "valid responses",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
