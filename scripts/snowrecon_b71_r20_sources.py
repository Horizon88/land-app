"""One-shot public evidence log. Preserve refusals and never follow redirects."""

from pathlib import Path
import hashlib, json, os, sys, requests
from snowrecon_b71_r20_disk import check
from urllib.parse import urlsplit, urldefrag

folder = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane20/public"
folder.mkdir(exist_ok=True, parents=True)
log = folder / "log.json"


def get(items):
    if os.getenv("SNOWRECON_R20_FETCH") != "1":
        raise RuntimeError("Use the frozen public receipts")
    records = json.loads(log.read_bytes()) if log.exists() else []
    old = []
    for n in [10, *range(12, 20)]:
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
        if not check(name, 1):
            break
        row = dict(name=name, url=url)
        records.append(row)
        seen.add(urldefrag(url)[0].rstrip("/"))
        log.write_text(json.dumps(records))
        try:
            with requests.get(url, timeout=20, stream=True, allow_redirects=False) as res:
                row["status"] = res.status_code
                if res.status_code != 200:
                    continue
                if int(res.headers.get("Content-Length", 0)) >= 5000000:
                    row["skip"] = "size"
                    continue
                buf = bytearray()
                for block in res.iter_content(16384):
                    if len(buf) + len(block) >= 5000000:
                        row["skip"] = "size"
                        break
                    buf.extend(block)
                if "skip" in row:
                    continue
                row.update(sha256=hashlib.sha256(buf).hexdigest(), bytes=len(buf))
                (folder / name).write_bytes(buf)
        except requests.RequestException as e:
            row["error"] = type(e).__name__
        finally:
            log.write_text(json.dumps(records))
            print(name, row.get("status"), row.get("bytes"), flush=True)


if __name__ == "__main__":
    get(sys.argv[1:])
