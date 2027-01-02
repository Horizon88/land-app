"""One ledger row per frozen group. Potentially incomplete relief is never an exclusion."""

from snowrecon_b71_r24_bounds import *

LABELS = [
    "prior",
    "area ceiling",
    "inset diagonal ceiling",
    "no native samples",
    "native relief ceiling",
    "no witnessed native corridor start",
    "lowest observed corridor snow unresolved or below gate",
    "cap hold",
    "search",
]


def rank():
    c, a = data24()
    native = read(D24 / "native")
    code = np.zeros(len(a), np.uint8)
    queue = []
    for k, d in native["lots"].items():
        t = c["towns"][k]
        t["code"] = k
        off = t["start"]
        rows, g, area, span = mask24(t, a[off : off + sum(t["counts"])])
        rows += off
        code[rows] = 1
        select = area >= 6000 + 100 * math.pi - 1e-4
        code[rows[select]] = 2
        select &= span >= 300 - 1e-6
        rows = rows[select]
        g = g[select]
        span = span[select]
        lo = np.full(len(t["ids"]) + 1, np.inf)
        hi = -lo
        z = lo.copy()
        gap = np.zeros(len(z), bool)
        good = gap.copy()
        for i, r in d.items():
            i = int(i)
            gap[i] = bool(r.get("void") or any(not native["pins"][u] for u in r["keys"]))
            if "lo" in r:
                lo[i], hi[i] = r["lo"], r["hi"]
            if "lowest" in r:
                z[i] = r["lowest"]["z"]
                good[i] = r["lowest"]["live"] == "pass"
        relief = hi[g].max(1) - lo[g].min(1)
        base = g[np.arange(len(g)), z[g].argmin(1)]
        status = np.select(
            [~np.isfinite(relief), (relief < 140) & ~gap[g].any(1), ~np.isfinite(z[base]), ~good[base]],
            [3, 4, 5, 6],
            default=7,
        )
        code[rows] = status
        ix = np.flatnonzero(status == 7)
        angle = np.degrees(np.arctan2(relief, span))
        print(k, Counter(status.tolist()), flush=True)
        queue.append(
            np.rec.fromarrays(
                [
                    np.full(len(ix), 2 if k == "20583" else 0),
                    -relief[ix],
                    ~((angle[ix] >= 15) & (angle[ix] <= 25)),
                    (g[ix] > 0).sum(1),
                    rows[ix],
                ],
                names="belt,drop,angle,size,row",
            )
        )
    order = np.sort(np.concatenate(queue), order=["belt", "drop", "angle", "size", "row"])["row"][:60000]
    code[order] = 8
    write(D24 / "order", order.tolist())
    Path(P24 + "_ledger.bin.gz").write_bytes(gzip.compress(code.tobytes(), mtime=0))
    Path(P24 + "_native.json.gz").write_bytes(
        gzip.compress(json.dumps(native, separators=(",", ":")).encode(), mtime=0)
    )
    print(np.bincount(code))


if __name__ == "__main__":
    rank()
