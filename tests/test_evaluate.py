import numpy as np

from claims_risk import evaluate


def test_at_budget_counts_top_k():
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 1])
    score = np.array([0.9, 0.8, 0.7, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.05])
    precision, recall = evaluate.at_budget(y, score, 0.2)  # top 2
    assert precision == 0.5
    assert recall == 1 / 3
    precision, recall = evaluate.at_budget(y, score, 0.3)  # top 3
    assert precision == 2 / 3


def test_fold_metrics_perfect_ranking():
    y = np.array([0, 0, 0, 1, 1])
    m = evaluate.fold_metrics(y, y.astype(float), [0.4], np.ones(5, bool))
    assert m["pr_auc"] == m["roc_auc"] == 1.0
    assert m["precision_at_40%"] == m["recall_at_40%"] == 1.0
