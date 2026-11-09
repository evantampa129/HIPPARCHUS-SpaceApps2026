"""Reference two-sided Clopper-Pearson interval (test helper ONLY: not part of the contract package)."""
import math


# Exact binomial cumulative probability P(X <= k) for n trials with success chance p.
def _cdf_le(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


# Slow exact Clopper-Pearson interval, used to check the fast implementation.
def clopper_pearson(k, n, alpha=0.05):
    lo = 0.0 if k == 0 else _bisect(lambda p: 1 - _cdf_le(k - 1, n, p) - alpha / 2)
    hi = 1.0 if k == n else _bisect(lambda p: _cdf_le(k, n, p) - alpha / 2, decreasing=True)
    return lo, hi


# Find the root of f on [0, 1] by plain bisection.
def _bisect(f, decreasing=False):
    a, b = 0.0, 1.0
    for _ in range(200):
        m = (a + b) / 2
        if (f(m) < 0) != decreasing:
            a = m
        else:
            b = m
    return (a + b) / 2
