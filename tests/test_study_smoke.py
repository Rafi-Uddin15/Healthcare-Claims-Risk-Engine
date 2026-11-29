from claims_risk import cli, study


def test_study_runs_end_to_end(tables, cfg, tmp_path):
    results = study.run(tables, cfg)
    folds = results["fold_metrics"]
    assert len(folds) == 3 * 6 * 3  # folds x (4 nested + 2 standalone) feature sets x models
    assert set(results["gains"]["to"]) == {"aggregates", "network", "neighbour_labels"}
    assert folds["pr_auc"].between(0, 1).all()
    assert results["dataset"]["unlabelled_providers_in_graph"] == 5
    assert set(results["shap_importance"]["group"]) <= {
        "volume",
        "aggregates",
        "network",
        "neighbour_labels",
    }
    cli.write(results, cfg, tmp_path)
    assert (tmp_path / "summary.csv").is_file()
    assert (tmp_path / "figures" / "shap_top.png").is_file()
