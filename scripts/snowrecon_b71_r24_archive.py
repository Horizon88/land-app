"""Stream verified source XML to private geometry only."""

from snowrecon_b71_r24_road import *
from snowrecon_b71_r10_land import whole


def extract(k):
    d = read(D24 / "before")["archives"][k]
    src = Path(d["path"])
    f = D24 / ("whole" + k)
    if f.exists():
        return
    assert src.name == d["name"] and hashfile(src) == d["pin"]
    subprocess.run(["df", "-h", "."], check=True)
    disk()
    temp = f.with_suffix(".part")
    count = 0
    with gzip.open(temp, "wb", compresslevel=1) as out:
        for g, _ in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(src)):
            out.write(g.wkb_hex.encode() + b"\n")
            count += 1
            if count % 10000 == 0:
                disk()
    temp.replace(f)
    print(k, count, flush=True)


if __name__ == "__main__":
    archives = read(D24 / "before")["archives"]
    with mp.get_context("fork").Pool(5) as pool:
        list(
            pool.imap_unordered(
                extract,
                sorted(
                    archives,
                    key=lambda k: (
                        k not in ("06365", "06203", "15225", "15226", "20486", "21203"),
                        archives[k]["size"],
                    ),
                ),
            )
        )
