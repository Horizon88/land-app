import numpy as np


def strict(n, required, errors):
    return (
        n >= 0.99 * required and len(errors) > 0 and bool(np.all(np.abs(errors) <= 0.5))
    )
