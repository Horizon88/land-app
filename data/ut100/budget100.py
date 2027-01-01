"""Per-stage limits, in addition to the inherited disk checks and byte ledger."""

from live90 import checked, W


def bounded(*args, **kwargs):
    spent = W / "bytes"
    if spent.exists() and int(spent.read_text()) >= 1024**3 - 32 * 1024**2:
        raise RuntimeError("1 GiB reserve")
    return checked(*args, **kwargs)
