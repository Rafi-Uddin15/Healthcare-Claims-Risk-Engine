"""Repeated stratified CV over nested feature sets and three model families."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from claims_risk import evaluate, features

log = logging.getLogger(__name__)


def make_model(name: str, params: dict, seed: int):
    if name == "logreg":
        # every feature is non-negative and heavy-tailed, so log1p before scaling
        return make_pipeline(
            FunctionTransformer(np.log1p), StandardScaler(), LogisticRegression(**params)
        )
    if name == "random_forest":
        return RandomForestClassifier(**params, n_jobs=-1, random_state=seed)
    if name == "xgboost":
        return xgb.XGBClassifier(**params, n_jobs=-1, random_state=seed, tree_method="hist")
    raise ValueError(f"unknown model {name}")


def feature_sets(agg: list[str], net: list[str], nbr: list[str]) -> dict[str, list[str]]:
    return {
        "volume": ["n_claims"],
        "aggregates": agg,
        "network": agg + net,
        "neighbour_labels": agg + net + nbr,
        # standalone sets separate "no signal" from "signal the aggregates already carry"
        "network_only": net,
        "neighbour_only": nbr,
    }


def build(tables: dict[str, pd.DataFrame]):
    c = features.prepare_claims(tables["claims"], tables["benes"])
    agg = features.aggregates(c)
    net, projections = features.network(c)
    y = tables["labels"].set_index("Provider")["fraud"]
    x = agg.join(net).loc[y.index]
    if x.isna().any().any():
        raise ValueError(f"missing feature values: {x.columns[x.isna().any()].tolist()}")
    return c, x, y, list(agg.columns), list(net.columns), projections, net.index


def run(tables: dict[str, pd.DataFrame], cfg: dict) -> dict[str, pd.DataFrame | dict]:
    seed, budgets = cfg["seed"], cfg["audit_budgets"]
    c, x, y, agg_cols, net_cols, projections, providers = build(tables)
    low_volume_cut = float(x["n_claims"].median())
    cv = RepeatedStratifiedKFold(
        n_splits=cfg["cv"]["folds"], n_repeats=cfg["cv"]["repeats"], random_state=seed
    )
    rows, oof, shap_parts = [], [], []
    shap_cfg = cfg["shap"]
    for i, (tr, te) in enumerate(cv.split(x, y)):
        repeat, fold = divmod(i, cfg["cv"]["folds"])
        known = y.iloc[tr]
        nbr = features.neighbour_labels(projections, providers, known).loc[y.index]
        xf = x.join(nbr)
        sets = feature_sets(agg_cols, net_cols, list(nbr.columns))
        y_tr, y_te = y.iloc[tr].to_numpy(), y.iloc[te].to_numpy()
        low = xf["n_claims"].iloc[te].to_numpy() <= low_volume_cut
        for set_name in cfg["feature_sets"] + cfg.get("standalone_sets", []):
            cols = sets[set_name]
            for model_name, params in cfg["models"].items():
                model = make_model(model_name, params, seed + i)
                model.fit(xf.iloc[tr][cols], y_tr)
                score = model.predict_proba(xf.iloc[te][cols])[:, 1]
                m = evaluate.fold_metrics(y_te, score, budgets, low)
                rows.append(
                    {
                        "repeat": repeat,
                        "fold": fold,
                        "feature_set": set_name,
                        "model": model_name,
                        **m,
                    }
                )
                if repeat == 0:
                    oof.append(
                        pd.DataFrame(
                            {
                                "Provider": y.index[te],
                                "feature_set": set_name,
                                "model": model_name,
                                "y": y_te,
                                "score": score,
                            }
                        )
                    )
                if repeat == 0 and (model_name, set_name) == (
                    shap_cfg["model"],
                    shap_cfg["feature_set"],
                ):
                    contrib = model.get_booster().predict(
                        xgb.DMatrix(xf.iloc[te][cols]), pred_contribs=True
                    )[:, :-1]  # last column is the bias term
                    shap_parts.append(pd.DataFrame(contrib, columns=cols))
        log.info("split %d/%d done", i + 1, cv.get_n_splits())

    folds = pd.DataFrame(rows)
    oof = pd.concat(oof, ignore_index=True)
    return {
        "fold_metrics": folds,
        "summary": summarise(folds),
        "gains": gains(folds, cfg["feature_sets"], budgets),
        "calibration": calibration(oof, cfg["calibration_bins"]),
        "shap_importance": shap_importance(pd.concat(shap_parts), agg_cols, net_cols),
        "dataset": describe(tables, c, x, y, projections, low_volume_cut),
    }


def summarise(folds: pd.DataFrame) -> pd.DataFrame:
    metrics = [m for m in folds.columns if m not in ("repeat", "fold", "feature_set", "model")]
    s = folds.groupby(["feature_set", "model"], sort=False)[metrics].agg(["mean", "std"])
    s.columns = [f"{m}_{stat}" for m, stat in s.columns]
    return s.reset_index()


def gains(folds: pd.DataFrame, order: list[str], budgets: list[float]) -> pd.DataFrame:
    """Paired per-fold change from each feature set to the next, for each model."""
    metrics = ["pr_auc", f"precision_at_{max(budgets):.0%}", "pr_auc_low_volume"]
    rows = []
    for model, g in folds.groupby("model", sort=False):
        wide = g.pivot_table(
            index=["repeat", "fold"], columns="feature_set", values=metrics, dropna=False
        )
        for before, after in zip(order, order[1:], strict=False):
            for m in metrics:
                d = (wide[(m, after)] - wide[(m, before)]).dropna()
                rows.append(
                    {
                        "model": model,
                        "from": before,
                        "to": after,
                        "metric": m,
                        "mean_change": d.mean(),
                        "std_change": d.std(),
                        "folds_improved": int((d > 0).sum()),
                        "folds": len(d),
                    }
                )
    return pd.DataFrame(rows)


def calibration(oof: pd.DataFrame, bins: int) -> pd.DataFrame:
    rows = []
    for (set_name, model), g in oof.groupby(["feature_set", "model"], sort=False):
        frac, mean = calibration_curve(g["y"], g["score"], n_bins=bins, strategy="quantile")
        rows += [
            {"feature_set": set_name, "model": model, "mean_predicted": p, "observed_fraud_rate": o}
            for p, o in zip(mean, frac, strict=True)
        ]
    return pd.DataFrame(rows)


def shap_importance(
    contrib: pd.DataFrame, agg_cols: list[str], net_cols: list[str]
) -> pd.DataFrame:
    def group(col: str) -> str:
        if col == "n_claims":
            return "volume"
        if col in agg_cols:
            return "aggregates"
        return "network" if col in net_cols else "neighbour_labels"

    imp = contrib.abs().mean().sort_values(ascending=False)
    return pd.DataFrame(
        {
            "feature": imp.index,
            "mean_abs_shap": imp.to_numpy(),
            "group": [group(c) for c in imp.index],
        }
    )


def describe(tables, c, x, y, projections, low_volume_cut) -> dict:
    labelled = c["Provider"].isin(y.index)
    return {
        "labelled_providers": len(y),
        "fraud_providers": int(y.sum()),
        "prevalence": float(y.mean()),
        "unlabelled_providers_in_graph": int(c.loc[~labelled, "Provider"].nunique()),
        "claims_labelled": int(labelled.sum()),
        "claims_unlabelled": int((~labelled).sum()),
        "beneficiaries": int(c["BeneID"].nunique()),
        "graph_edges": {k: int(p.nnz // 2) for k, p in projections.items()},
        "isolated_providers": {
            k: int((np.diff(p.indptr) == 0).sum()) for k, p in projections.items()
        },
        "low_volume_cut_claims": low_volume_cut,
        "low_volume_providers": int((x["n_claims"] <= low_volume_cut).sum()),
        "low_volume_fraud": int(y[x["n_claims"] <= low_volume_cut].sum()),
    }
