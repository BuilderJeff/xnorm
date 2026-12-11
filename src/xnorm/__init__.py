"""Normalized excess volatility (x_norm) for binary prediction-market prices."""

from .bootstrap import bootstrap_ci
from .buckets import BUCKETS, lifetime_bucket
from .core import PathTerms, path_terms, resample_first, with_settlement, x_norm, x_norm_from_terms

__version__ = "0.1.0"

__all__ = [
    "BUCKETS",
    "PathTerms",
    "bootstrap_ci",
    "lifetime_bucket",
    "path_terms",
    "resample_first",
    "with_settlement",
    "x_norm",
    "x_norm_from_terms",
]
