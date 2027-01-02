"""Run a single frozen GSI batch. Receipts survive interruption, no retry."""

import gzip, json, sys, shutil, subprocess, hashlib, io
from urllib.request import urlopen
from urllib.error import HTTPError
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import numpy as np
from snowrecon_dem import GSI, decode_gsi

D = Path.home() / ".cache/snowrecon/r177"


def fetch(batch):
    D.mkdir(exist_ok=True)
    subprocess.run(["df", "-h", "/"], check=True)
    plan = json.load(gzip.open("docs/snowrecon_r177_plan.json.gz"))
    rows = [r for r in plan["queue"] if r["batch"] == batch]
    assert 0 < len(rows) <= 100 and len(plan["queue"]) * 1024**2 <= 2**30

    def one(row):
        k = row["key"]
        assert k in plan["inventory"]
        name = k.replace("/", "-")
        path = D / (name + ".png")
        log = D / (name + ".json")
        if log.exists():
            return json.loads(log.read_bytes())
        assert not path.exists() and shutil.disk_usage("/").free >= 6 * 2**30
        url = GSI.format(layer="dem1a_png", **dict(zip(("z", "x", "y"), k.split("/"))))
        rec = dict(key=k, batch=batch, status="interrupted")
        with log.open("x") as f:
            json.dump(rec, f)
        raw = b""
        try:
            with urlopen(url, timeout=24) as resp:
                raw = resp.read(1024**2)
                rec["http"] = resp.status
            assert len(raw) < 1024**2
            with Image.open(io.BytesIO(raw)) as im:
                assert im.size == (256, 256) and im.format == "PNG"
                pixels = int(
                    np.isfinite(decode_gsi(np.asarray(im.convert("RGB")))).sum()
                )
            with path.open("xb") as f:
                f.write(raw)
            rec.update(
                status=(
                    "complete" if pixels == 65536 else "partial" if pixels else "empty"
                ),
                pixels=pixels,
            )
        except HTTPError as e:
            raw = e.read(1024**2)
            rec.update(http=e.code, status="empty" if e.code == 404 else "error")
        except OSError as e:
            rec.update(status="error", error=type(e).__name__)
        rec.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        rec["date"] = datetime.now(timezone.utc).date().isoformat()
        rec["match"] = rec["sha256"] == plan["inventory"][k]
        log.write_text(json.dumps(rec))
        return rec

    with ThreadPoolExecutor(2) as pool:
        for i, r in enumerate(pool.map(one, rows)):
            print(i, r["key"], r["status"], r["bytes"], flush=True)


if __name__ == "__main__":
    fetch(int(sys.argv[1]))
