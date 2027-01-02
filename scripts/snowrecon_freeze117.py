"""One forest publication check and the remaining one-to-three-lot O19 replays."""

import sys, re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import snowrecon_replay116 as replay
from snowrecon_onward116 import B, P, prior, read, save, patch, base, r, now

D = B / "freeze"
W = prior.W.parent / "o19_117"


def stage(k):
    with patch.multiple(prior, D=D, W=W):
        return prior.stage(k)


def clean(k):
    with patch.multiple(prior, D=D, W=W):
        prior.clean(k)


def winter():
    stage("winter")
    entries = []
    denied = {x["url"] for x in read(B / "pages.json") if x["http"] in (401, 403)}
    for forest in ("bitterroot", "lolo"):
        url = "https://www.fs.usda.gov/r01/" + forest + "/recreation/winter-sports"
        assert url not in denied
        when = now()
        body = base.meter.fetch(forest + " winter sports", url)
        links = []
        if body:
            doc = BeautifulSoup(body, "html.parser")
            links = [
                urljoin(url, x["href"])
                for x in doc.select("a[href]")
                if re.search(
                    "osvum|winter travel|over.snow|motor vehicle|mvum", str(x), re.I
                )
            ]
        entries.append(
            dict(
                url=url, time=when, http=r.log["requests"][-1].get("http"), links=links
            )
        )
        print(entries[-1], flush=True)
    save(
        D / "winter.json",
        dict(
            sources=entries,
            segments=[0, 1, 3],
            OSVUM="unknown",
            MVUM="unknown",
            season="unknown",
        ),
    )
    clean("winter")


def prepare():
    folder = D / "basin"
    folder.mkdir(exist_ok=True)
    save(folder / "retained.json", read(B / "basin/retained.json"))
    queue = read(B / "onward/queue.json")
    fits = {}
    ps = replay.block.shapes()
    for row in queue:
        if len(row["lots"]) > 3:
            continue
        fit = replay.b.prev.fit(replay.sh.union_all([ps[k] for k in row["lots"]]))
        assert (
            row["fit"] == fit
            and fit["status"] == "qualified"
            and row["start_margin_m"] >= 0
        )
        i = 25 + len(fits)
        fits[i] = dict(row, status="eligible", replay=i)
    assert len(fits) == 7
    save(folder / "fits.json", fits)
    save(D / "queue.json", [x for x in queue if len(x["lots"]) > 3])


def run():
    with patch.multiple(replay, D=D, W=W, stage=stage):
        replay.acquire()
        replay.replay()


def steep():
    block = replay.block
    from snowrecon_o19_115 import sh, m, edge, transform, P

    ps = block.shapes()
    data = []
    for folder, i in [(D, i) for i in range(25, 32)]:
        stop = read(folder / f"stop-{i}.json")
        job = m.f.n.row(
            str(i), transform(edge.ll, sh.union_all([ps[k] for k in stop["lots"]]))
        )
        with patch.multiple(m, D=D, W=W):
            raw, t, _, p, _ = m.window("basin", i, job)
        z, t = m.loop.smaller(raw, t)
        mask = m.sweep.geometry_mask([p], z.shape, t, invert=True)
        steep = m.sweep.base_angle(z)[mask] > 35
        assert float(100 * steep.mean()) == stop["terrain"]["steep_pct"]
        data.append(
            dict(
                lots=stop["lots"],
                area_m2=9 * int(mask.sum()),
                steep_m2=9 * int(steep.sum()),
                **stop["terrain"],
            )
        )
    save(D / "steep.json", data)


def freeze():
    from snowrecon_publish_block115 import classify

    rows = []
    for i, item in enumerate(read(D / "steep.json"), 25):
        stop = read(D / f"stop-{i}.json")
        route = read(D / f"route-{i}.json")
        high = read(D / f"high-{i}.json")
        item.update(
            replay=i,
            label=classify(read(D / "basin/native.json")[0], stop, route, high),
            margin_m=stop["best"]["start_m"] - stop["fit"]["floor_m"],
            travel=stop["travel"],
            exposure_m2=route["exposure"]["area_m2"],
        )
        rows.append(item)
    save(
        D / "result.json",
        dict(
            rows=rows,
            status="free_sources_exhausted",
            reopen_if=[
                "Published local winter or motor route designation or documented passage",
                "New title, boundary survey, listing or operating-control evidence",
                "Site-specific avalanche or service evidence",
            ],
        ),
    )


def cleanup():
    clean("basin")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
