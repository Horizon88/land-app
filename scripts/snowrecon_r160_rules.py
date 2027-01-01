"""Width convention used in the B71 review. Apply only to the source measured."""

PUBLIC = ("hoan", "kokuyu", "A45")


def measure(area, length, total):
    return dict(
        m2=area,
        length=length,
        width=2 * area / length if length else 0,
        pct=100 * area / total,
    )


def stops(sources):
    return sorted(k for k, x in sources.items() if k not in PUBLIC or x["width"] > 5)
