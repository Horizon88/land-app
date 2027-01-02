"""Anonymous read-only photo research. Single worker and persistent refusal log."""

from pathlib import Path
import requests, os, hashlib, time, shutil, json, sys
from urllib.parse import urlsplit, urlencode

root = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane21"
log = root / "photos"


def fetch(key, url):
    rows = json.loads(log.read_bytes()) if log.exists() else []
    if any(t["url"] == url or t["key"] == key for t in rows):
        return
    domain = urlsplit(url).hostname
    if any(urlsplit(t["url"]).hostname == domain and t.get("status") in [401, 403, 429] for t in rows):
        return
    assert url.startswith("https://") and key.isalnum() and len(rows) < 60
    time.sleep(1.1)
    free = shutil.disk_usage(root).free
    assert free >= 6 * 2**30
    t = dict(key=key, url=url, time=time.time(), free=free)
    rows.append(t)
    log.write_text(json.dumps(rows))
    try:
        r = requests.get(
            url,
            headers={"User-Agent": "SnowRecon-survey/1.0 (+https://github.com/Horizon88/land-app)"},
            timeout=18,
            allow_redirects=False,
        )
        t["status"] = r.status_code
        if r.status_code == 200:
            (root / key).write_bytes(r.content)
            t["sha256"] = hashlib.sha256(r.content).hexdigest()
            t["bytes"] = len(r.content)
    except requests.RequestException as e:
        t["error"] = type(e).__name__
    log.write_text(json.dumps(rows))
    print(t, flush=True)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        key, url = arg.split("=", 1)
        if key.startswith("commons"):
            url = "https://commons.wikimedia.org/w/api.php?" + urlencode(
                dict(
                    action="query",
                    generator="search",
                    gsrsearch=url,
                    gsrnamespace=6,
                    gsrlimit=10,
                    prop="imageinfo",
                    iiprop="url|extmetadata",
                    format="json",
                )
            )
        fetch(key, url)
