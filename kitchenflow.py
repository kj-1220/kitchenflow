"""Arrival-count sampling shared by the current kitchen model."""
import math


def sample_poisson(rng, lam):
    if lam <= 0:
        return 0
    # Efficient normal approximation for volumes > 25, exact for smaller counts.
    if lam > 25:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit = math.exp(-lam)
    p, count = 1.0, 0
    while p > limit:
        p *= rng.random()
        count += 1
    return count - 1
