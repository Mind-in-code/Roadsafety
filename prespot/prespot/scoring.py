"""Risk scoring: empirical-Bayes near-miss rates, turned into a ranked hotspot list.

For each segment we know the fleet passes n and the near-misses y. The raw rate
y/n is noisy on quiet roads, so it is shrunk toward the average for that road
class with a gamma-Poisson (empirical Bayes) model, the same idea road safety
engineers use for crash data (the Highway Safety Manual's EB method):

    rate ~ Gamma(alpha, beta)          prior, fitted per road class
    y | rate ~ Poisson(rate * n)
    posterior mean = (y + alpha) / (n + beta)

Crashes scale with risk per vehicle times traffic, so the hotspot score is
posterior rate x daily traffic volume: the expected number of near-misses a
day among ALL road users on that segment. That score ranks segments.

`confidence` is the posterior probability that a segment truly belongs in the
top k, from Monte Carlo draws of the gamma posteriors.
"""
from __future__ import annotations

import numpy as np


def eb_prior(y: np.ndarray, n: np.ndarray) -> tuple[float, float]:
    """Method-of-moments gamma prior for Poisson rates with exposure n."""
    ok = n > 0
    y, n = y[ok], n[ok]
    if len(y) < 3 or y.sum() == 0:
        m = (y.sum() + 0.5) / (n.sum() + 1.0)
        return 0.5, 0.5 / m
    m = y.sum() / n.sum()
    rates = y / n
    var_between = np.average((rates - m) ** 2, weights=n) - m / np.mean(n)
    var_between = max(var_between, (0.05 * m) ** 2)
    alpha = m * m / var_between
    return float(alpha), float(alpha / m)


def eb_rates(y: np.ndarray, n: np.ndarray, groups: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Posterior (shape, rate, mean) per segment, prior fitted within each group."""
    shape = np.empty(len(y)); rate = np.empty(len(y))
    for g in np.unique(groups):
        idx = groups == g
        a, b = eb_prior(y[idx], n[idx])
        shape[idx] = y[idx] + a
        rate[idx] = n[idx] + b
    return shape, rate, shape / rate


def prespot_score(y, n, volume, groups):
    shape, rate, mean = eb_rates(np.asarray(y, float), np.asarray(n, float), groups)
    return mean * volume, shape, rate


def top_k_confidence(shape, rate, volume, k: int, draws: int = 1000, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    samp = rng.gamma(shape[None, :], 1.0 / rate[None, :], (draws, len(shape))) * volume[None, :]
    kth = np.partition(samp, -k, axis=1)[:, -k][:, None]
    return (samp >= kth).mean(axis=0)


def top_k(score: np.ndarray, k: int, rng: np.random.Generator | None = None) -> np.ndarray:
    """Indices of the k highest scores (ties broken at random)."""
    rng = rng or np.random.default_rng(0)
    jitter = rng.random(len(score)) * 1e-9 * (np.abs(score).max() + 1)
    return np.argsort(-(score + jitter))[:k]


def morth_black_spots(serious_3yr: np.ndarray, fatalities_3yr: np.ndarray | None = None) -> np.ndarray:
    """MoRTH rule: >= 5 fatal/grievous crashes, or >= 10 deaths, in 3 years on a <=500 m stretch."""
    flag = serious_3yr >= 5
    if fatalities_3yr is not None:
        flag |= fatalities_3yr >= 10
    return np.where(flag)[0]
