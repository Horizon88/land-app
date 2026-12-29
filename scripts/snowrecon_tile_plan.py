"""Deterministic coverage order. This module has no I/O or terrain fetches."""

from fractions import Fraction
import shapely as sh
import snowrecon_lidar as lidar
import snowrecon_snowline as snow


def halo(code):
    return sh.union_all(
        [
            snow.mesh_cell(key)
            for i, (key, _) in enumerate(snow.neighborhood(code))
            if 1 <= i // 5 <= 3 and 1 <= i % 5 <= 3
        ]
    )


def keys(window):
    left, top, right, bottom = lidar.tile_bounds(window, 17)
    return {(x, y) for x in range(left, right + 1) for y in range(top, bottom + 1)}


def priority(row):
    return (-row["margin_cm"], row["furano_km"], -(row["relief_5a"] or 0), row["code"])


def order(groups, footprints, cap, *, greedy=True):
    """Take a prefix, never skip expensive cells after the first overflow.
    Continue the hypothetical union separately for a reproducible follow-up.
    Each group contains mesh codes in descending priority.
    """
    union = set()
    result = []
    for codes in groups:
        remaining = dict.fromkeys(codes)
        if len(remaining) != len(codes):
            raise ValueError("duplicate mesh")
        scale = max(1, 2 * (len(codes) - 1))
        ranks = {k: i for i, k in enumerate(codes)}
        while remaining:

            def value(k):
                i = ranks[k]
                return (Fraction(scale - i, max(1, len(footprints[k] - union))), -i)

            k = max(remaining, key=value) if greedy else next(iter(remaining))
            del remaining[k]
            extra = footprints[k] - union
            union.update(extra)
            result.append(
                dict(
                    code=k,
                    index=len(result) + 1,
                    priority_rank=ranks[k] + 1,
                    weight=(scale - ranks[k]) / scale,
                    new_keys=len(extra),
                    cumulative=len(union),
                    selected=len(union) <= cap,
                )
            )
    return result
