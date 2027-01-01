"""Extract only public-coordinate geometry from verified local archives."""

from snowrecon_r159 import T, read, inp, sha, hashes, Path, sh, np
import pickle


def parse(f):
    from snowrecon_r145 import few, r

    a = read(inp.R159)
    pins = a["pins"].get(f.name, [])
    if [f.stat().st_size, sha(f.read_bytes())] not in pins:
        return
    code = f.name[:5]
    if not a["towns"][code]["pinned"]:
        return
    if (T / code).exists():
        return
    gs = np.array([g for g, _ in few.b.whole_lots(r.v.fringe.stream(f))])
    assert len(gs) == a["extents"][code]["whole"]
    with open(T / code, "wb") as out:
        pickle.dump(dict(zip(hashes(gs), gs)), out)
    print(code, len(gs), flush=True)


if __name__ == "__main__":
    import multiprocessing

    files = [Path(p) for p in (T / "paths").read_text().splitlines()]
    d = read(inp.R159)
    with multiprocessing.get_context("fork").Pool(3) as pool:
        pool.map(
            parse,
            [
                f
                for f in files
                if f.name[:5] in d["extents"]
                and (
                    d["extents"][f.name[:5]]["within40"]
                    or d["towns"][f.name[:5]]["methods"]["R151 outer band"]["status"]
                    == "screened"
                )
            ],
            chunksize=1,
        )
