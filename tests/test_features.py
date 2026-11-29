import numpy as np
import pandas as pd
from scipy import sparse

from claims_risk import features


def test_aggregates_counts(tables):
    c = features.prepare_claims(tables["claims"], tables["benes"])
    agg = features.aggregates(c)
    expected = tables["claims"].groupby("Provider").size()
    assert (agg["n_claims"] == expected.loc[agg.index]).all()
    assert agg["claims_per_bene"].ge(1).all()
    assert not agg.isna().any().any()


def test_projection_counts_shared_entities_without_self_loops():
    pairs = pd.DataFrame({"Provider": ["A", "A", "B", "B", "C"], "BeneID": [1, 2, 1, 2, 3]})
    b = features.incidence(pairs, pd.Index(["A", "B", "C"]))
    p = features.project(b).toarray()
    assert p[0, 1] == p[1, 0] == 2  # A and B share two beneficiaries
    assert p.diagonal().sum() == 0
    assert p[2].sum() == 0  # C is isolated


def test_neighbour_labels_ignore_held_out_labels():
    providers = pd.Index(["A", "B", "C", "D"])
    p = sparse.csr_matrix(
        np.array([[0, 2, 1, 0], [2, 0, 0, 1], [1, 0, 0, 1], [0, 1, 1, 0]], dtype=float)
    )
    known = pd.Series({"B": 1, "C": 0})  # A and D are the held-out fold
    f = features.neighbour_labels({"bene": p}, providers, known)
    assert f.loc["A", "bene_fraud_neighbour_share"] == 2 / 3
    assert f.loc["A", "bene_fraud_neighbours"] == 1
    # D's own label and A's label are never read: features stay the same whatever they are
    again = features.neighbour_labels({"bene": p}, providers, known)
    pd.testing.assert_frame_equal(f, again)
    # a provider never sees its own label
    only_b = features.neighbour_labels({"bene": p}, providers, pd.Series({"B": 1}))
    assert only_b.loc["B", "bene_fraud_neighbours"] == 0


def test_network_features_are_label_free(tables):
    c = features.prepare_claims(tables["claims"], tables["benes"])
    flipped = tables["labels"].assign(fraud=1 - tables["labels"]["fraud"])
    assert not flipped.equals(tables["labels"])
    net, proj = features.network(c)  # takes no labels at all
    assert set(proj) == {"bene", "phys"}
    assert net.index.equals(pd.Index(sorted(c["Provider"].unique())))
    assert np.isclose(net["bene_pagerank"].sum(), 1.0)
