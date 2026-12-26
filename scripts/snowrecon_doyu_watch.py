"""Informational Hokkaido DOP check. Only the daily job opts into issues."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HOST = "www.fics.pref.hokkaido.lg.jp"
PAGE = "https://www.pref.hokkaido.lg.jp/sr/dyr/DOP.html"
WATCH = Path(__file__).resolve().parents[1] / "data/snowrecon_doyu_watch.json"
TITLE = "道有林 server reachable: run snowrecon_forest.py --doyu-polygons"
# All R3 downloads, including districts crossed by screen candidates.
ZONES = {f"199{district}00": zone for zone, districts in (
    (30171, (10, 11, 12)), (30172, (13, 14, 16, 18, 19, 21, 23)),
    (30173, (24, 26, 27))) for district in districts}


def url(code):
    return f"https://{HOST}/FILE/2021DOPFILE/DLD1/{code}.zip"


def head(code):
    try:
        with urlopen(Request(url(code), method="HEAD"), timeout=10) as response:
            return response.status
    except HTTPError as exc:
        return exc.code
    except OSError:
        return 0


def maintenance(html):
    text = re.sub(r"<[^>]*>|\s+", "", html)
    return "メンテナンス作業中" in text or "ダウンロードをご利用いただけません" in text


def probe():
    try:
        dns = bool(socket.getaddrinfo(HOST, 443))
    except OSError:
        dns = False
    with ThreadPoolExecutor(8) as pool:
        statuses = dict(zip(ZONES, pool.map(head, ZONES)))
    try:
        with urlopen(Request(PAGE, headers={"User-Agent": "Mozilla/5.0 SnowRecon"}), timeout=30) as response:
            html = response.read().decode("utf-8")
            if "道有林" not in html:
                raise ValueError("unexpected DOP page")
            notice = maintenance(html)
    except (OSError, ValueError) as exc:
        print("Cannot verify maintenance status:", exc)
        notice = True  # fail closed until the page confirms recovery
    return dict(checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                dns_ok=dns, http=statuses, maintenance_notice=notice)


def notify(report):
    if not (report["dns_ok"] and 200 in report["http"].values() and not report["maintenance_notice"]):
        return
    titles = subprocess.check_output([
        "gh", "api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100",
        "--jq", ".[] | select(.pull_request == null) | .title"], text=True)
    if TITLE not in titles.splitlines():
        subprocess.run(["gh", "issue", "create", "--title", TITLE, "--body",
                        "Follow the SnowRecon 道有林 recovery steps in docs/AI_HANDOFF.md."], check=True)


if __name__ == "__main__":
    try:
        status = probe()
        print(json.dumps(status))
        for path in (WATCH, WATCH.parents[1] / "docs" / WATCH.name):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(status, indent=2) + "\n")
            tmp.replace(path)
        if "--issue" in sys.argv:
            notify(status)
    except Exception as exc:
        print("Informational DOP check failed:", exc, file=sys.stderr)
