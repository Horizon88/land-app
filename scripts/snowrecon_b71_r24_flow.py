"""Run 143 D8 on the complete connection, keeping raw values on any range gap."""

from snowrecon_b71_r24_pair import *
import requests

original_window = flow.offline


def cover_window(asset, start, size, live):
    try:
        return original_window(asset, start, size, False)
    except ValueError:
        pass
    url = asset["href"]
    assert "esa-worldcover.s3.eu-central-1.amazonaws.com" in url and "N36E138" in url
    key = sha(f"{url}:{start}:{size}".encode())
    f = D24 / "ranges"
    rows = read(f) if f.exists() else {}
    dest = D24 / key
    if dest.exists():
        return dest.read_bytes()
    if key in rows or len(rows) >= 12 or any(r.get("status") in (401, 403, 429) for r in rows.values()):
        raise ValueError("missing WorldCover range")
    subprocess.run(["df", "-h", "."], check=True)
    assert shutil.disk_usage(".").free >= 6 * 2**30 and size < 5000000
    rows[key] = dict(url=url, start=start, size=size)
    write(f, rows)
    try:
        with requests.get(
            url,
            headers={"Range": f"bytes={start}-{start+size-1}", "Accept-Encoding": "identity"},
            stream=True,
            allow_redirects=False,
            timeout=18,
        ) as response:
            rows[key]["status"] = response.status_code
            if response.status_code != 206 or not response.headers.get("Content-Range", "").startswith(
                f"bytes {start}-{start+size-1}/"
            ):
                raise ValueError("range unavailable")
            data = response.raw.read(size + 1)
            assert len(data) == size
            rows[key]["sha256"] = sha(data)
            dest.write_bytes(data)
            return data
    except requests.RequestException as e:
        raise ValueError(type(e).__name__)
    finally:
        write(f, rows)


def audit():
    setup24()
    rows = read(D24 / "packet")
    folder = D24 / "exposure"
    folder.mkdir(exist_ok=True)
    paths = v.paths5
    for x in rows:
        cat = x["upperCat"]
        pt = x["lift"]["line"][1]
        end = x["trial"]["reference"][0]
        line = v.local(sh.LineString([pt, *cat["path"], end]))
        cat.update(
            snap=[
                v.local(sh.Point(a)).distance(v.local(sh.Point(b)))
                for a, b in [(pt, cat["path"][0]), (end, cat["path"][-1])]
            ],
            fullOutside=line.difference(v.local(v.shape5(x))).length,
        )
        with patch.multiple(
            flow, T=folder, path=locate20, acquire13=lambda keys: None, offline=cover_window
        ), patch.object(v, "paths5", lambda t: dict(paths(t), upper=line)):
            flow.audit(x)
        x["flow"] = read(folder / ("flow" + x["id"]))
    write(D24 / "complete", rows)


if __name__ == "__main__":
    audit()
