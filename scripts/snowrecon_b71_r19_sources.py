"""One-shot public evidence log. Preserve refusals and never follow redirects."""

from pathlib import Path
import hashlib, json, os, shutil, sys, subprocess, requests
from urllib.parse import urlsplit, urldefrag

folder = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane19/public"
folder.mkdir(exist_ok=True, parents=True)
log = folder / "log.json"


def get(items):
    if os.getenv("SNOWRECON_R19_FETCH") != "1":
        raise RuntimeError("Use the frozen public receipts")
    records = json.loads(log.read_bytes()) if log.exists() else []
    old = []
    for n in [10, *range(12, 19)]:
        p = Path(f"docs/snowrecon_b71_r{n}.json")
        d = json.loads(p.read_bytes())
        old += d.get("public", [])
    seen = {
        urldefrag(r["url"])[0].rstrip("/") for r in old + records if isinstance(r, dict) and "url" in r
    }
    for arg in items:
        name, url = arg.split("=", 1)
        if urldefrag(url)[0].rstrip("/") in seen:
            continue
        assert name.isalnum() and not any(r["name"] == name for r in records)
        assert len(records) < 20 and url.startswith("https://")
        assert not any(
            r.get("status") in (401, 403) and urlsplit(r["url"]).hostname == urlsplit(url).hostname
            for r in old + records
            if isinstance(r, dict) and "url" in r
        )
        subprocess.run(["df", "-h", "."], check=True)
        assert shutil.disk_usage(".").free >= 5 * 2**30
        row = dict(name=name, url=url)
        records.append(row)
        seen.add(url.rstrip("/"))
        log.write_text(json.dumps(records))
        try:
            res = requests.get(url, timeout=19, allow_redirects=False)
            row.update(status=res.status_code, sha256=hashlib.sha256(res.content).hexdigest())
            if res.status_code == 200:
                (folder / name).write_bytes(res.content)
        except requests.RequestException as e:
            row["error"] = type(e).__name__
        finally:
            log.write_text(json.dumps(records))
            print(len(records), name, row.get("status"), flush=True)


if __name__ == "__main__":
    get(sys.argv[1:])
