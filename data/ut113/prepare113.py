"""One Wasatch export, surface masks applied independently per source and parcel."""

from block112 import *
from queue113 import D, batch
from supplement101 import urls

anchor = "00-0009-9692"


def parts(k):
    return k.split("|")[-1].split("+")


def stage():
    ids = sorted({i for k in batch() for i in parts(k)})
    raw = (
        {i: sh.from_wkb(g) for i, g in read(W / "sgid113").items()}
        if (W / "sgid113").exists()
        else s.get_geo("Wasatch", ids)
    )
    write(W / "sgid113", {i: g.wkb_hex for i, g in raw.items()})
    p = sh.union_all(list(raw.values()))
    print(len(ids), p.bounds, flush=True)
    md = fetch(urls["Wasatch"][0], params=dict(f="json")).json()
    print(
        [
            f["name"]
            for f in md["fields"]
            if re.search(
                "parcel|serial|lot|pin|taxid|acct|propid|subdiv", f["name"], re.I
            )
        ],
        flush=True,
    )

    window = read("data/snowrecon_us_blocks_ut_nv_id/windows.json")["windows"][anchor]
    with ThreadPoolExecutor(6) as pool:
        n.mosaic.acquire(
            "wasatch", p, [v["url"] for v in window["windows"]], pool, 32612
        )
    meta = read(W / "wasatch/block.info")
    write(D / "grid.json", meta)
    print(meta["missing"], flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        stage()
