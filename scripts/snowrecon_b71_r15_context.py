"""Restore complete local neighbourhoods from the very same pinned archives."""

from snowrecon_b71_r15_keys import *
import snowrecon_b71_r12_rebuild as rebuild
import snowrecon_b71_r12_region as region15


@lru_cache(1)
def all_lots(k):
    if k == K:
        return pickle.loads((T / "wholeN").read_bytes())
    rebuild.run(k)
    return whole(k)


def network15(k):
    gs = all_lots(k)
    if k[:2] in ["02", "03", "05", "06"] and not (T / ("local" + k)).exists():
        with patch.object(region15, "lots", lambda _: gs):
            region15.region_network(k)


if __name__ == "__main__":
    for k in sys.argv[1:]:
        network15(k)
