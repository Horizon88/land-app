"""Public catalogue retries. Never persist response bodies except validated ZIPs."""

from pathlib import Path
import json, zipfile, time, hashlib, shutil, requests, datetime, os
from urllib.parse import urlencode

ROOT = Path(os.environ.get("HONSHU_RETRY", Path.home() / ".cache/snowrecon/honshu-retry"))

log = ROOT / "history.json"
repo = Path(__file__).resolve().parents[1]
moj = json.loads((repo / "scripts/snowrecon_honshu_closed_sources.json").read_bytes())["moj"]
towns = {
    c: v
    for s in json.loads((repo / "docs/snowrecon_honshu_closed.json").read_bytes())["seeds"]
    for c, v in s["towns"].items()
}


def guard():
    if shutil.disk_usage(ROOT).free < 5 * 1024**3 + 200 * 1024**2:
        raise RuntimeError("disk")


def get(url, code, kind, history, n):
    guard()
    time.sleep(1.1 * 2 ** (n - 1))
    row = dict(
        url=url, utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), kind=kind, attempt=n
    )
    history.append(row)
    try:
        with requests.get(url, stream=True, timeout=45, allow_redirects=False) as r:
            row["status"] = r.status_code
            if r.is_redirect and kind == "resource":
                from urllib.parse import urljoin, urlsplit

                dest = urljoin(url, r.headers["Location"])
                if (
                    urlsplit(dest).scheme == "https"
                    and urlsplit(dest).netloc in ("www.geospatial.jp", "aigid.jp")
                    and dest != url
                    and not any(v["url"] == dest and v["attempt"] == n for v in history)
                ):
                    return get(dest, code, kind, history, n)
            if not r.ok or r.is_redirect:
                return
            if kind == "catalogue":
                urls = {
                    v["url"]
                    for x in r.json()["result"]["results"]
                    for v in x["resources"]
                    if Path(v["url"]).name.startswith(code + "-") and v["url"].endswith("-2026.zip")
                }
                row["matches"] = len(urls)
                if len(urls) == 1:
                    return urls.pop()
            else:
                p = ROOT / (code + ".part")
                try:
                    with p.open("wb") as f:
                        for chunk in r.iter_content(1024**2):
                            guard()
                            if not f.tell() and not chunk.startswith(b"PK"):
                                row["error"] = "not_zip"
                                return
                            f.write(chunk)
                    with zipfile.ZipFile(p) as z:
                        if (
                            not any(v.lower().endswith((".xml", ".zip")) for v in z.namelist())
                            or z.testzip()
                        ):
                            raise zipfile.BadZipFile
                    row.update(sha256=hashlib.sha256(p.read_bytes()).hexdigest(), size=p.stat().st_size)
                    p.rename(ROOT / Path(url).name)
                finally:
                    p.unlink(missing_ok=True)
    except (ValueError, KeyError, requests.RequestException, zipfile.BadZipFile) as e:
        row["error"] = type(e).__name__


def run():
    ROOT.mkdir(parents=True, exist_ok=True)
    histories = json.loads(log.read_text()) if log.exists() else {}
    for c, v in moj.items():
        if "error" not in v:
            continue
        h = histories.setdefault(c, [])
        n = 1 + sum(x["kind"] == "catalogue" for x in h)
        if n > 3 or any("sha256" in x for x in h):
            continue
        if h and time.time() - datetime.datetime.fromisoformat(h[-1]["utc"]).timestamp() < 600:
            continue
        url = "https://www.geospatial.jp/ckan/api/3/action/package_search?" + urlencode(
            dict(q=towns[c] + " 登記所備付地図", rows=100)
        )
        direct = get(url, c, "catalogue", h, n)
        if not direct and v["error"] == "not_zip":
            direct = v["url"]
        if direct:
            get(direct, c, "resource", h, n)
        log.write_text(json.dumps(histories, indent=2) + "\n")
        print(c, n, h[-1].get("status"), flush=True)


if __name__ == "__main__":
    run()
