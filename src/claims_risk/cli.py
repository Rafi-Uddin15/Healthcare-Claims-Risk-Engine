"""`claims-risk download` fetches the data; `claims-risk run` writes every table and figure."""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import yaml

from claims_risk import data, plots, study

log = logging.getLogger("claims_risk")
ROOT = Path(__file__).resolve().parents[2]


def load_config(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def write(results: dict, cfg: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, table in results.items():
        if name == "dataset":
            (out / "dataset.json").write_text(json.dumps(table, indent=2) + "\n")
        else:
            table.to_csv(out / f"{name}.csv", index=False, float_format="%.4f")
    fig = out / "figures"
    summary, prevalence = results["summary"], results["dataset"]["prevalence"]
    summary = summary[summary["feature_set"].isin(cfg["feature_sets"])]  # nested sets only
    plots.by_feature_set(
        summary,
        "pr_auc",
        "PR-AUC (mean ± sd over folds)",
        prevalence,
        fig / "pr_auc_by_feature_set.png",
    )
    b = f"{max(cfg['audit_budgets']):.0%}"
    plots.by_feature_set(
        summary,
        f"precision_at_{b}",
        f"precision auditing top {b}",
        prevalence,
        fig / "precision_at_budget.png",
    )
    plots.calibration(results["calibration"], cfg["shap"]["feature_set"], fig / "calibration.png")
    plots.shap_top(results["shap_importance"], cfg["shap"]["top"], fig / "shap_top.png")
    log.info("wrote results to %s", out)


def main() -> None:
    p = argparse.ArgumentParser(prog="claims-risk")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="fetch and checksum the Kaggle archive")
    d.add_argument("--out", type=Path, default=ROOT / "data" / "raw")
    r = sub.add_parser("run", help="run the cross-validated study")
    r.add_argument("--data", type=Path, default=ROOT / "data" / "raw")
    r.add_argument("--config", type=Path, default=ROOT / "configs" / "default.yaml")
    r.add_argument("--out", type=Path, default=ROOT / "results")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    if args.cmd == "download":
        data.download(args.out)
        return
    cfg = load_config(args.config)
    started = time.time()
    write(study.run(data.load(args.data), cfg), cfg, args.out)
    log.info("finished in %.0f s", time.time() - started)


if __name__ == "__main__":
    main()
