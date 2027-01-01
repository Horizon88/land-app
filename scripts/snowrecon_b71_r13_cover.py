"""Pin WorldCover byte ranges within the public request cap."""

from snowrecon_b71_r13_flow import *
import snowrecon_b71_r12_sources as web
import hashlib


def ranged(asset, start, size, live):
    try:
        return original(asset, start, size, False)
    except ValueError:
        pass
    url = asset["href"]
    key = hashlib.sha256(f"{url}:{start}:{size}".encode()).hexdigest()
    if (
        len(web.log) >= 32
        or any(t["name"] == key for t in web.log)
        or (a.cache / (key + ".error")).exists()
    ):
        raise ValueError("range unavailable")
    for _ in range(2):
        if len(web.log) >= 32:
            break
        subprocess.run(["df", "-h", "."], check=True)
        disk()
        item = dict(name=key, url=url, start=start, size=size)
        web.log.append(item)
        try:
            with web.requests.get(
                url,
                headers={"Range": f"bytes={start}-{start+size-1}", "Accept-Encoding": "identity"},
                stream=True,
                allow_redirects=False,
                timeout=20,
            ) as r:
                item["status"] = r.status_code
                if r.status_code != 206 or not r.headers.get("Content-Range", "").startswith(
                    f"bytes {start}-{start+size-1}/"
                ):
                    raise ValueError("range refused")
                raw = r.raw.read(size + 1)
                if len(raw) != size:
                    raise ValueError("short range")
                item["sha256"] = hashlib.sha256(raw).hexdigest()
                (a.cache / key).write_bytes(raw)
                return raw
        except web.requests.RequestException as e:
            item["error"] = type(e).__name__
        finally:
            write(web.manifest, web.log)
    raise ValueError("network unavailable")


if __name__ == "__main__":
    import snowrecon_b71_r13_flow as flow

    init()
    flow.offline = ranged
    for q in select():
        h = q["shape"]
        f = T / ("flow" + h)
        if f.exists() and any(d["open"] is None for d in read(f)["segments"].values()):
            f.replace(T / ("raw" + h))
        audit(read(T / ("route" + h)))
