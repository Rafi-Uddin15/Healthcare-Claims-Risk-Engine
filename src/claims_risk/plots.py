"""Figures for the README, drawn only from the result tables."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

MODEL_COLORS = {"logreg": "#4C72B0", "random_forest": "#55A868", "xgboost": "#C44E52"}
GROUP_COLORS = {
    "volume": "#8C8C8C",
    "aggregates": "#4C72B0",
    "network": "#55A868",
    "neighbour_labels": "#C44E52",
}


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def by_feature_set(
    summary: pd.DataFrame, metric: str, ylabel: str, baseline: float | None, path: Path
) -> None:
    order = list(dict.fromkeys(summary["feature_set"]))
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for i, (model, g) in enumerate(summary.groupby("model", sort=False)):
        g = g.set_index("feature_set").loc[order]
        x = [j + (i - 1) * 0.08 for j in range(len(order))]
        ax.errorbar(
            x,
            g[f"{metric}_mean"],
            yerr=g[f"{metric}_std"],
            marker="o",
            capsize=3,
            label=model,
            color=MODEL_COLORS.get(model),
        )
    if baseline is not None:
        ax.axhline(baseline, ls=":", color="grey", label="random ranking")
    ax.set_xticks(range(len(order)), order)
    ax.set_ylabel(ylabel)
    ax.set_xlabel("feature set (each adds to the one on its left)")
    ax.legend(frameon=False)
    _save(fig, path)


def calibration(cal: pd.DataFrame, feature_set: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    for model, g in cal[cal["feature_set"] == feature_set].groupby("model", sort=False):
        ax.plot(
            g["mean_predicted"],
            g["observed_fraud_rate"],
            marker="o",
            label=model,
            color=MODEL_COLORS.get(model),
        )
    ax.plot([0, 1], [0, 1], ls=":", color="grey")
    ax.set_xlabel("mean predicted probability")
    ax.set_ylabel("observed fraud rate")
    ax.set_title(f"Calibration, '{feature_set}' features (repeat 0)", fontsize=10)
    ax.legend(frameon=False)
    _save(fig, path)


def shap_top(imp: pd.DataFrame, top: int, path: Path) -> None:
    d = imp.head(top).iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.5, 0.32 * top + 1))
    ax.barh(d["feature"], d["mean_abs_shap"], color=[GROUP_COLORS[g] for g in d["group"]])
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in GROUP_COLORS.values()]
    ax.legend(handles, GROUP_COLORS.keys(), frameon=False, loc="lower right")
    ax.set_xlabel("mean |SHAP| (log-odds), XGBoost, out-of-fold")
    _save(fig, path)
