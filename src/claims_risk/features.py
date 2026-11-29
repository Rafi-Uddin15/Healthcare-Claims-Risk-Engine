"""Provider features: claim aggregates, label-free network structure, fold-safe neighbour labels.

Only `neighbour_labels` touches fraud labels, and it is given the training-fold labels alone.
"""

from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd
from scipy import sparse

PHYSICIAN_COLS = ["AttendingPhysician", "OperatingPhysician", "OtherPhysician"]
NETWORKS = ("bene", "phys")


def prepare_claims(claims: pd.DataFrame, benes: pd.DataFrame) -> pd.DataFrame:
    """One row per claim with the beneficiary fields the aggregates need."""
    chronic = [c for c in benes.columns if c.startswith("ChronicCond_")]
    b = benes[["BeneID", "DOB", "DOD", "RenalDiseaseIndicator", *chronic]].copy()
    b["chronic_count"] = (b[chronic] == 1).sum(axis=1)
    b["dead"] = b["DOD"].notna().astype(int)
    b["renal"] = (b["RenalDiseaseIndicator"] == "Y").astype(int)
    c = claims.merge(
        b[["BeneID", "DOB", "chronic_count", "dead", "renal"]], on="BeneID", how="left"
    )
    start = pd.to_datetime(c["ClaimStartDt"])
    c["duration"] = (pd.to_datetime(c["ClaimEndDt"]) - start).dt.days
    c["age"] = (start - pd.to_datetime(c["DOB"])).dt.days / 365.25
    c["n_diag"] = c.filter(like="ClmDiagnosisCode_").notna().sum(axis=1)
    c["n_proc"] = c.filter(like="ClmProcedureCode_").notna().sum(axis=1)
    c["has_operating"] = c["OperatingPhysician"].notna().astype(int)
    return c


def aggregates(c: pd.DataFrame) -> pd.DataFrame:
    """Per-provider claim aggregates (the usual feature set for this dataset)."""
    g = c.groupby("Provider")
    f = pd.DataFrame(
        {
            "n_claims": g.size(),
            "inpatient_share": g["inpatient"].mean(),
            "reimb_sum": g["InscClaimAmtReimbursed"].sum(),
            "reimb_mean": g["InscClaimAmtReimbursed"].mean(),
            "reimb_max": g["InscClaimAmtReimbursed"].max(),
            "reimb_std": g["InscClaimAmtReimbursed"].std().fillna(0),
            "deductible_mean": g["DeductibleAmtPaid"].mean().fillna(0),
            "duration_mean": g["duration"].mean(),
            "n_benes": g["BeneID"].nunique(),
            "n_attending": g["AttendingPhysician"].nunique(),
            "diag_codes_mean": g["n_diag"].mean(),
            "proc_codes_mean": g["n_proc"].mean(),
            "primary_diag_diversity": g["ClmDiagnosisCode_1"].nunique() / g.size(),
            "operating_share": g["has_operating"].mean(),
            "age_mean": g["age"].mean(),
            "dead_share": g["dead"].mean(),
            "chronic_mean": g["chronic_count"].mean(),
            "renal_share": g["renal"].mean(),
        }
    )
    f["claims_per_bene"] = f["n_claims"] / f["n_benes"]
    f["claims_per_attending"] = f["n_claims"] / f["n_attending"].clip(lower=1)
    return f


def incidence(pairs: pd.DataFrame, providers: pd.Index) -> sparse.csr_matrix:
    """Binary provider x entity matrix from (Provider, entity) rows."""
    pairs = pairs.dropna().drop_duplicates()
    rows = providers.get_indexer(pairs.iloc[:, 0])
    cols, _ = pd.factorize(pairs.iloc[:, 1])
    data = np.ones(len(pairs))
    return sparse.csr_matrix((data, (rows, cols)), shape=(len(providers), cols.max() + 1))


def project(b: sparse.csr_matrix) -> sparse.csr_matrix:
    """Provider x provider counts of shared entities, without self-loops."""
    p = (b @ b.T).tocsr()
    p.setdiag(0)
    p.eliminate_zeros()
    return p


def network(c: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, sparse.csr_matrix]]:
    """Label-free structure of the shared-beneficiary and shared-physician provider graphs."""
    providers = pd.Index(sorted(c["Provider"].unique()))
    phys = c.melt(id_vars="Provider", value_vars=PHYSICIAN_COLS)[["Provider", "value"]]
    bipartite = {
        "bene": incidence(c[["Provider", "BeneID"]], providers),
        "phys": incidence(phys, providers),
    }
    feats, projections = {}, {}
    for name, b in bipartite.items():
        row_deg = np.asarray(b.sum(axis=1)).ravel()
        ent_deg = np.asarray(b.sum(axis=0)).ravel()
        safe = np.maximum(row_deg, 1)
        p = project(b)
        pagerank = nx.pagerank(nx.from_scipy_sparse_array(p), weight="weight")
        feats[f"{name}_degree"] = np.asarray((p > 0).sum(axis=1)).ravel()
        feats[f"{name}_strength"] = np.asarray(p.sum(axis=1)).ravel()
        feats[f"{name}_pagerank"] = np.array([pagerank[i] for i in range(len(providers))])
        feats[f"{name}_shared_frac"] = (b @ (ent_deg > 1)) / safe
        feats[f"{name}_providers_per_entity"] = (b @ ent_deg) / safe
        projections[name] = p
    return pd.DataFrame(feats, index=providers), projections


def neighbour_labels(
    projections: dict[str, sparse.csr_matrix], providers: pd.Index, known: pd.Series
) -> pd.DataFrame:
    """Share and count of known-fraud neighbours, using only the labels in `known`.

    `known` maps provider -> 0/1 for the training fold; every other provider counts as unlabelled.
    The projections have no self-loops, so a provider never sees its own label.
    """
    k = pd.Series(0.0, index=providers)
    f = pd.Series(0.0, index=providers)
    k[known.index] = 1.0
    f[known.index] = known.astype(float)
    feats = {}
    for name, p in projections.items():
        known_w = p @ k.to_numpy()
        fraud_w = p @ f.to_numpy()
        feats[f"{name}_fraud_neighbour_share"] = np.divide(
            fraud_w, known_w, out=np.zeros_like(fraud_w), where=known_w > 0
        )
        feats[f"{name}_fraud_neighbours"] = (p > 0).astype(float) @ f.to_numpy()
    return pd.DataFrame(feats, index=providers)
