"""One request per new public URL. No redirect following or restricted sources."""

from snowrecon_b71_r14_legacy import *
import requests, shutil
from hashlib import sha256

public = T / "public"
public.mkdir(exist_ok=True)
manifest = public / "log.json"
seen = set(x[1] for x in read("docs/snowrecon_b71_r10_free.json")["sources"])
seen.update(x["url"] for x in read(OLD + ".json")["evidence"]["log"] + prev()["public"])
log = read(manifest) if manifest.exists() else []


def get(name, url):
    if url in seen or any(x["url"] == url for x in log):
        return
    assert url.startswith("https://") and len(log) < 40
    subprocess.run(["df", "-h", "."], check=True)
    disk()
    item = dict(name=name, url=url)
    log.append(item)
    try:
        res = requests.get(url, timeout=25, allow_redirects=False)
        item.update(status=res.status_code, sha256=sha256(res.content).hexdigest())
        if res.status_code == 200:
            (public / name).write_bytes(res.content)
    except requests.RequestException as e:
        item["error"] = type(e).__name__
    finally:
        write(manifest, log)
        print(len(log), name, item.get("status", item.get("error")), flush=True)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        get(*arg.split("=", 1))
