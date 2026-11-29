"""Ranking metrics for an audit team that can review only the top-scored fraction of providers."""

from __future__ import annotations

import math

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


def at_budget(y: np.ndarray, score: np.ndarray, frac: float) -> tuple[float, float]:
    """Precision and recall when auditing the top `frac` of providers by score."""
    k = max(1, math.ceil(frac * len(y)))
    top = np.argsort(-score, kind="stable")[:k]
    hits = y[top].sum()
    return hits / k, hits / max(y.sum(), 1)


def fold_metrics(
    y: np.ndarray, score: np.ndarray, budgets: list[float], low_volume: np.ndarray
) -> dict[str, float]:
    m = {
        "pr_auc": average_precision_score(y, score),
        "roc_auc": roc_auc_score(y, score),
        "brier": brier_score_loss(y, score),
        "prevalence": y.mean(),
    }
    for b in budgets:
        m[f"precision_at_{b:.0%}"], m[f"recall_at_{b:.0%}"] = at_budget(y, score, b)
    yl = y[low_volume]
    m["pr_auc_low_volume"] = average_precision_score(yl, score[low_volume]) if yl.any() else np.nan
    return m
