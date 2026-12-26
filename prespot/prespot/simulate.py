"""City-scale simulation: crash history, and near-misses seen by a rider fleet.

Running the raw-signal detector over every trip of a 250-rider fleet for 90 days
would take hours, so the city-scale model works at the event level instead:

* each fleet pass over a segment produces true near-misses at a rate tied to
  the segment's latent risk;
* the detector then keeps each true event with the recall measured on raw
  traces, and adds false events at the measured false-alarm rate per km.

Crashes and near-misses share the latent risk but are NOT identical: a per-
segment "coupling noise" term (lognormal, sigma = `coupling_sigma`) breaks the
link, because a road can produce many near-misses without matching crashes
(or the reverse). The sensitivity analysis varies this term to find where
PreSpot stops beating crash history.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .network import Network

SERIOUS_PER_YEAR = 60.0       # fatal + grievous crashes a year on the ~190 km network
                              # (about 0.7 reported crashes of any severity per road-km a year)
SERIOUS_SHARE = 0.45          # share of all reported crashes that are serious
NEAR_MISS_PER_PASS = 0.003    # network-average true near-misses per segment pass
RIDER_KM_PER_DAY = 90.0       # delivery rider, typical shift


@dataclass
class DetectorModel:
    recall_brake: float = 0.95
    recall_swerve: float = 0.95
    false_per_km: float = 0.01


@dataclass
class FleetData:
    passes: np.ndarray        # (days, n_seg) fleet passes per day
    brakes: np.ndarray        # (days, n_seg) detected hard brakes
    swerves: np.ndarray       # (days, n_seg) detected swerves
    coupling: np.ndarray      # (n_seg,) the hidden near-miss/crash mismatch factor

    @property
    def events(self) -> np.ndarray:
        return self.brakes + self.swerves


def simulate_crashes(net: Network, years: float, rng: np.random.Generator,
                     per_year: float = SERIOUS_PER_YEAR) -> tuple[np.ndarray, np.ndarray]:
    """Return (serious, all) crash counts per segment over `years`."""
    mu = net.expected_serious_crashes(per_year)
    serious = rng.poisson(mu * years)
    slight = rng.poisson(mu * years * (1 - SERIOUS_SHARE) / SERIOUS_SHARE)
    return serious, serious + slight


def coupling_factor(n: int, sigma: float, rng: np.random.Generator) -> np.ndarray:
    return rng.lognormal(-sigma ** 2 / 2, sigma, n)


def simulate_fleet(net: Network, n_riders: int, days: int, rng: np.random.Generator,
                   coupling: np.ndarray, detector: DetectorModel | None = None,
                   risk: np.ndarray | None = None) -> FleetData:
    det = detector or DetectorModel()
    risk = net.risk if risk is None else risk
    L = net.length
    # riders spread over the network in proportion to traffic (volume x length)
    share = net.volume * L / (net.volume * L).sum()
    passes_rate = n_riders * RIDER_KM_PER_DAY * 1000.0 * share / L          # per day
    # true near-miss rate per pass, scaled so the network average is NEAR_MISS_PER_PASS
    # scale fixed by the baseline city, so changing `risk` on a few roads leaves
    # every other road's near-miss rate exactly as it was
    scale = NEAR_MISS_PER_PASS / np.average(net.risk * coupling, weights=passes_rate)
    nm = risk * coupling * scale
    sw = net.swerve_share
    passes = rng.poisson(np.broadcast_to(passes_rate, (days, net.n)))
    true_nm = rng.poisson(passes * nm)
    true_sw = rng.binomial(true_nm, sw)
    true_br = true_nm - true_sw
    false_ev = rng.poisson(passes * L / 1000.0 * det.false_per_km)
    false_sw = rng.binomial(false_ev, 0.5)
    brakes = rng.binomial(true_br, det.recall_brake) + (false_ev - false_sw)
    swerves = rng.binomial(true_sw, det.recall_swerve) + false_sw
    return FleetData(passes=passes, brakes=brakes, swerves=swerves, coupling=coupling)
