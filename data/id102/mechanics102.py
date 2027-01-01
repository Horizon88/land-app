"""Shared mechanics for the Idaho screen and offline fixtures."""

from itertools import combinations
from snowrecon_fs_edge_corners import polygon


def split(a, b):
    return {
        i: r
        for i, g in a.items()
        if g.intersects(b)
        for r in [polygon(g.intersection(b))]
        if r.area
    }


def combos(parts, linked, roots):
    for n in range(1, 4):
        for ids in combinations(parts, n):
            if not roots.intersection(ids):
                continue
            if n == 1 or all(any(j in linked[i] for j in ids) for i in ids):
                yield ids


def same(a, b):
    return bool(a and a == b)
