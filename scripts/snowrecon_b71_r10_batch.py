"""Resume from completed municipality checkpoints, without new downloads."""

from snowrecon_b71_r10_bounds import *
from snowrecon_b71_r10_grain import grain


def town(k):
    if (T / ("bound" + k)).exists():
        return
    if not (T / ("graph" + k)).exists():
        run(k)
    grain(k)
    terrain(k)


if __name__ == "__main__":
    with mp.get_context("fork").Pool(2) as pool:
        list(pool.imap_unordered(town, sys.argv[1:]))
