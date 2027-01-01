"""Random helpers with the right shape for human timing and movement."""
import math


def clamp(value, low, high):
    return max(low, min(high, value))


def lognormal(rng, median, sigma, low=0.0, high=float("inf"), attempts=64):
    """Positive, right-skewed value: most results near the median, long tail."""
    value = median
    for _ in range(attempts):
        value = median * math.exp(rng.gauss(0.0, sigma))
        if low <= value <= high:
            return value
    return clamp(value, low, high)
