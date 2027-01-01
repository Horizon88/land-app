"""Opt-in S2-P extension of snowrecon_search_gate2. Coordinates are projected metres."""

from hashlib import sha256
import shapely as sh
import snowrecon_search_gate2 as gate


def source_hash(private):
    """Digest the actual clipped polygon union, independent of ring order."""
    if private.geom_type not in ("Polygon", "MultiPolygon") or not private.is_valid:
        raise ValueError("expected a valid private polygon union")
    return sha256(sh.to_wkb(sh.normalize(private), byte_order=1)).hexdigest()


def clip_lot(lot, layers):
    """Each source supplies (public geometry, measured width, measured depth).
    Apply independently before union. Admissible strips are still cut away.
    Missing measurements for positive overlaps require review.
    """
    if not layers:
        raise ValueError("missing public layers")
    result = lot
    for name, (public, width, depth) in layers.items():
        if lot.intersection(public).area:
            if not all(v is not None and 0 <= v <= 5 for v in (width, depth)):
                raise ValueError(f"boundary review: {name}")
            result = result.difference(public)
    return result


_v2 = gate.paths


def paths(z, t, *, private, source_sha256, min_drop=0):
    """S2-P only. Pass the original DEM, including the S3 halo, without masking it."""
    digest = source_hash(private)
    if digest != source_sha256:
        raise ValueError("private source hash mismatch")
    if private.is_empty:
        return
    for row in _v2(z, t, footprint=private, min_drop=min_drop):
        yield dict(row, source_sha256=digest)


def upper_extent(private):
    """DEM read extent only. S3's existing 500 m flood and thresholds are unchanged."""
    return private.buffer(1000)
