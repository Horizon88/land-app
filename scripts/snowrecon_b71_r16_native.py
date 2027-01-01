"""Replay each complete qualified component once. Zero-byte receipts are coverage evidence."""

from snowrecon_b71_r16_roads import *


def native16(k, q):
    # When all 1,000 profiled starts are below the live floor and the search
    # is capped, CR-B cannot change the unresolved verdict. Do not infer a fail.
    class Cap(Exception):
        pass

    original = v.fit4

    def capped(site, keys):
        fit = original(site, keys)
        if fit.get("capped") and fit.get("lines"):
            samples = [snow(t["line"][0], t["base_m"], False) for t in fit["lines"]]
            if all(s["cm"] is not None and s["cm"] < s["required"] for s in samples):
                raise Cap
        return fit

    with patch.object(v, "fit4", capped):
        try:
            return test15(k, q)
        except Cap:
            return dict(id=q["shape"], verdict="unresolved (search cap)", reason="default lattice cap")


def run16(k):
    setup16()
    screen = read(L / ("screen" + k))["data"]
    if not screen:
        return
    done = set()
    count = Counter()
    for q in read(W / ("cases" + k))["queue"]:
        h = q["shape"]
        if h in done or not screen.get(h, [None])[0]:
            continue
        done.add(h)
        if not all(locate16(t).exists() for t in q["keys"]):
            continue
        dest = L / ("test" + h)
        if not dest.exists():
            d = (
                native16(k, q)
                if any(locate16(t).stat().st_size for t in q["keys"])
                else dict(id=h, verdict=n.native.VOID, reason="no DEM1A tiles")
            )
            write(dest.with_suffix(".part"), d)
            dest.with_suffix(".part").replace(dest)
        count[read(dest)["verdict"]] += 1
        if sum(count.values()) % 200 == 0:
            print(k, count, flush=True)
    print(k, "done", count, flush=True)


if __name__ == "__main__":
    a = prior15()
    with mp.get_context("fork").Pool(3, maxtasksperchild=1) as pool:
        list(pool.imap_unordered(run16, sorted(a["towns"], key=lambda k: (k[:2] != "03", k))))
