import numpy as np
import pandas as pd
import pytest


def synthetic_tables(n_providers: int = 40, n_unlabelled: int = 5, seed: int = 0) -> dict:
    """Tables with the Kaggle column names; fraud providers bill more and share beneficiaries."""
    rng = np.random.default_rng(seed)
    providers = [f"PRV{i:05d}" for i in range(n_providers + n_unlabelled)]
    fraud = (np.arange(n_providers) % 4 == 0).astype(int)
    benes = [f"BENE{i}" for i in range(120)]
    rows = []
    for i, prv in enumerate(providers):
        is_fraud = i < n_providers and fraud[i]
        pool = benes[:20] if is_fraud else benes[20:]
        for j in range(int(rng.integers(3, 8)) * (3 if is_fraud else 1)):
            rows.append(
                {
                    "BeneID": rng.choice(pool),
                    "ClaimID": f"CLM{i}_{j}",
                    "ClaimStartDt": "2009-03-01",
                    "ClaimEndDt": f"2009-03-0{1 + j % 5}",
                    "Provider": prv,
                    "InscClaimAmtReimbursed": float(rng.integers(10, 5000)),
                    "AttendingPhysician": f"PHY{i % 7}",
                    "OperatingPhysician": None,
                    "OtherPhysician": f"PHY{(i + 1) % 9}" if j % 2 else None,
                    "DeductibleAmtPaid": 0.0,
                    "ClmDiagnosisCode_1": str(rng.integers(100, 110)),
                    "ClmDiagnosisCode_2": None,
                    "ClmProcedureCode_1": None,
                    "inpatient": int(j % 3 == 0),
                }
            )
    bene = pd.DataFrame(
        {
            "BeneID": benes,
            "DOB": "1940-01-01",
            "DOD": [None] * 119 + ["2009-06-01"],
            "RenalDiseaseIndicator": "0",
            "ChronicCond_Cancer": 1,
            "ChronicCond_stroke": 2,
        }
    )
    labels = pd.DataFrame({"Provider": providers[:n_providers], "fraud": fraud})
    return {"labels": labels, "claims": pd.DataFrame(rows), "benes": bene}


@pytest.fixture
def tables():
    return synthetic_tables()


@pytest.fixture
def cfg():
    return {
        "seed": 0,
        "cv": {"folds": 3, "repeats": 1},
        "audit_budgets": [0.05, 0.10],
        "calibration_bins": 3,
        "feature_sets": ["volume", "aggregates", "network", "neighbour_labels"],
        "standalone_sets": ["network_only", "neighbour_only"],
        "models": {
            "logreg": {"C": 1.0, "max_iter": 2000},
            "random_forest": {"n_estimators": 20, "min_samples_leaf": 1},
            "xgboost": {"n_estimators": 20, "max_depth": 2},
        },
        "shap": {"model": "xgboost", "feature_set": "neighbour_labels", "top": 5},
    }
