# Healthcare Claims Risk Engine

**Do provider-network features find Medicare provider fraud better than per-provider claim
aggregates, when an auditor can review only the top 5-10% of providers?**

On the public Kaggle *Healthcare Provider Fraud Detection* data (5,410 labelled providers, 9.4%
flagged as potential fraud), the answer is **no**. Per-provider claim aggregates raise PR-AUC from
about 0.40 (claim volume alone) to about 0.70. Adding structure from the provider network
(beneficiaries and physicians shared between providers) and fold-safe "fraud neighbour" features
changes PR-AUC by less than 0.005 for every model, with no consistent direction across folds.
Scored on their own, the network features do find fraud (PR-AUC 0.41-0.43), but no better than
claim volume does, and the aggregates already carry that information: the network is informative
but redundant.

![PR-AUC by feature set](results/figures/pr_auc_by_feature_set.png)

## Data

[Healthcare Provider Fraud Detection Analysis](https://www.kaggle.com/datasets/rohitrox/healthcare-provider-fraud-detection-analysis)
on Kaggle, released under CC0 (public domain). It holds inpatient claims, outpatient claims and
beneficiary records, with a provider-level `PotentialFraud` label for the training split only.

From `results/dataset.json`:

| | |
|---|---|
| Labelled providers | 5,410 (506 fraud, prevalence 0.094) |
| Claims of labelled providers | 558,211 |
| Unlabelled providers (Kaggle test split), used only in the network | 1,353 with 135,392 claims |
| Beneficiaries | 148,072 |
| Shared-beneficiary provider graph | 263,026 edges, 19 isolated providers |
| Shared-physician provider graph | 9,893 edges, 1,471 isolated providers |

The Kaggle test split has no public labels, so it is never scored. Its claims are still part of
the provider graph, because an auditor sees every claim when ranking providers.

## Feature sets

Each set adds to the one before it:

1. **volume**: number of claims only. Fraud-flagged providers file far more claims, so this is
   the baseline any richer model must beat.
2. **aggregates**: 20 per-provider claim statistics (reimbursement sum/mean/max/sd, deductible,
   claim duration, inpatient share, beneficiaries and attending physicians, claims per
   beneficiary, diagnosis and procedure code counts, beneficiary age, mortality, chronic
   conditions, renal disease).
3. **network**: 10 label-free features from two provider-provider graphs, one linking providers
   that billed for the same beneficiary and one linking providers that share a physician. For each
   graph: degree, weighted degree, PageRank, share of the provider's beneficiaries/physicians seen
   by another provider, and mean providers per beneficiary/physician.
4. **neighbour_labels**: guilt by association. For each graph, the weighted share and count of a
   provider's neighbours that are known fraud. These are recomputed inside every CV split from the
   training-fold labels only. The graphs have no self-loops, so a provider never sees its own
   label (checked in `tests/test_features.py`).

Two **standalone** sets are scored as well, to tell "the network has no fraud signal" apart from
"its signal is already in the aggregates": **network_only** (the 10 network features) and
**neighbour_only** (the 4 neighbour-label features).

## Protocol

- Provider-level stratified 5-fold cross-validation, repeated 3 times (15 test folds).
- Models: logistic regression (log1p, then standardised), random forest (500 trees), XGBoost (400
  trees, depth 4). Hyperparameters are fixed in `configs/default.yaml`, and nothing is tuned on
  test folds. No class weights are used, so the predicted probabilities stay interpretable.
- Metrics per test fold: PR-AUC (the main metric, since only 9.4% are positive), ROC-AUC, Brier
  score, and precision and recall when auditing the top 5% and 10% of providers by score.
- Low-volume subgroup: PR-AUC on providers with at most 31 claims (the median), where volume
  cannot carry the ranking. This covers 2,729 providers, 66 of them fraud.
- Paired comparisons: each feature set against the previous one, on the same 15 folds.
- Explanation: XGBoost SHAP values from the booster's exact tree contributions, on out-of-fold
  predictions of the first repeat.

## Results

Mean ± sd over 15 test folds (`results/summary.csv`):

| Feature set | Model | PR-AUC | ROC-AUC | Precision @ top 5% | Precision @ top 10% | Recall @ top 10% | PR-AUC, low-volume |
|---|---|---|---|---|---|---|---|
| volume | logreg | 0.401 ± 0.039 | 0.810 | 0.469 | 0.377 | 0.406 | 0.045 |
| volume | random forest | 0.351 ± 0.046 | 0.741 | 0.423 | 0.328 | 0.354 | 0.055 |
| volume | XGBoost | 0.378 ± 0.049 | 0.788 | 0.466 | 0.334 | 0.360 | 0.054 |
| aggregates | logreg | 0.696 ± 0.029 | 0.942 | 0.773 | 0.610 | 0.657 | 0.354 |
| aggregates | random forest | 0.700 ± 0.034 | 0.938 | 0.771 | 0.608 | 0.655 | 0.340 |
| aggregates | XGBoost | 0.682 ± 0.026 | 0.936 | 0.755 | 0.590 | 0.635 | 0.364 |
| network | logreg | 0.695 ± 0.032 | 0.941 | 0.774 | 0.610 | 0.657 | 0.355 |
| network | random forest | 0.702 ± 0.035 | 0.937 | 0.783 | 0.614 | 0.661 | 0.334 |
| network | XGBoost | 0.682 ± 0.027 | 0.933 | 0.756 | 0.586 | 0.632 | 0.319 |
| neighbour_labels | logreg | 0.691 ± 0.031 | 0.941 | 0.768 | 0.607 | 0.654 | 0.354 |
| neighbour_labels | random forest | 0.700 ± 0.034 | 0.936 | 0.779 | 0.612 | 0.659 | 0.324 |
| neighbour_labels | XGBoost | 0.680 ± 0.024 | 0.932 | 0.760 | 0.583 | 0.628 | 0.317 |
| *network_only* | logreg | 0.428 ± 0.046 | 0.831 | 0.516 | 0.409 | 0.440 | 0.056 |
| *network_only* | random forest | 0.434 ± 0.050 | 0.820 | 0.527 | 0.408 | 0.439 | 0.038 |
| *network_only* | XGBoost | 0.405 ± 0.056 | 0.810 | 0.487 | 0.391 | 0.422 | 0.055 |
| *neighbour_only* | logreg | 0.304 ± 0.038 | 0.784 | 0.378 | 0.311 | 0.335 | 0.060 |
| *neighbour_only* | random forest | 0.286 ± 0.030 | 0.754 | 0.388 | 0.297 | 0.320 | 0.039 |
| *neighbour_only* | XGBoost | 0.285 ± 0.036 | 0.759 | 0.376 | 0.296 | 0.319 | 0.046 |

A random ranking has PR-AUC equal to the prevalence, 0.094.

**Paired change in PR-AUC** (`results/gains.csv`; folds where the later set scored higher, out of 15):

| Model | volume → aggregates | aggregates → network | network → neighbour_labels |
|---|---|---|---|
| logreg | +0.295 (15/15) | -0.001 (6/15) | -0.004 (1/15) |
| random forest | +0.348 (15/15) | +0.002 (11/15) | -0.002 (6/15) |
| XGBoost | +0.304 (15/15) | +0.000 (8/15) | -0.003 (5/15) |

What this shows:

- **Claim aggregates carry the signal.** At a 10% audit budget, about 61% of audited providers are
  fraud-flagged (random forest: 0.608, vs 0.094 at random), and about 66% of all flagged providers
  are found.
- **Network structure adds nothing measurable.** The change from aggregates to network is at most
  +0.002 PR-AUC, far smaller than the fold-to-fold sd (about 0.03). It improves in 6, 11 and 8 of
  15 folds for the three models.
- **Guilt-by-association features do not help either.** They lower mean PR-AUC slightly for all
  three models; logistic regression improves in only 1 of 15 folds.
- **The network is informative but redundant.** Alone, network features reach PR-AUC 0.41-0.43
  and neighbour labels 0.29-0.30, far above chance (0.094). But this is about what claim volume
  alone achieves (0.35-0.40), and on low-volume providers network-only PR-AUC is 0.04-0.06, close
  to that group's base rate (66 fraud among 2,729). The network mostly re-encodes how much a
  provider bills, which the aggregates already measure directly.
- **Not even where volume is uninformative.** On low-volume providers, network features change
  PR-AUC by +0.002 (logreg), -0.007 (random forest) and -0.045 (XGBoost, higher in only 3 of 15
  folds). That subgroup has only 66 fraud cases, so these estimates are noisy (sd 0.04-0.07).
- **Calibration is good without recalibration.** Brier scores are 0.047 (logreg, random forest)
  and 0.050 (XGBoost), against 0.071 for volume alone. The reliability curves stay close to the
  diagonal:

![Calibration](results/figures/calibration.png)

### What drives the flags (SHAP)

![Top SHAP features](results/figures/shap_top.png)

Total reimbursement dominates (mean |SHAP| 1.75 log-odds, `results/shap_importance.csv`). It is
followed by claims per beneficiary (0.48), maximum reimbursement (0.32) and mean claim duration
(0.28). The model does use network features (beneficiary PageRank, 0.20, is the 7th largest), but
the ablation above shows they replace information that the aggregates already carry rather than
adding new information.

## Limitations

- **The labels are provider-level "potential fraud" flags of unknown origin.** The dataset does
  not document how they were assigned. If they came from billing-volume rules, models built on
  billing aggregates would look good for that reason alone.
- **Single dataset, single year (2009 claims), no external test set.** CV folds share training
  data, so the fold sd understates the true uncertainty; read the paired fold counts as
  descriptive, not as a significance test.
- **The network is thin where it matters.** There are only 9,893 physician-sharing edges, and
  1,471 providers share no physician at all. A richer network (referrals, ownership, addresses)
  could behave differently.
- **Fixed hyperparameters.** Tuning in a nested CV might move individual models by a few points,
  but it is unlikely to turn a near-zero difference between nested feature sets on the same model
  into a real gain.

## Reproduce

Requires Python 3.10+; runs on CPU in about 3 minutes.

```bash
pip install -e ".[dev]"
claims-risk download     # fetches the Kaggle archive (no login needed) and verifies its SHA-256
claims-risk run          # writes results/*.csv, results/dataset.json, results/figures/*.png
pytest -q
```

Settings live in `configs/default.yaml`. The raw data goes to `data/raw/` and is not committed.

## Layout

```
src/claims_risk/
  data.py       download, checksum, load
  features.py   aggregates, network features, fold-safe neighbour labels
  evaluate.py   PR-AUC, audit-budget precision/recall, Brier
  study.py      repeated CV, paired gains, calibration, SHAP
  plots.py      figures from the result tables
  cli.py        claims-risk download | run
configs/default.yaml
results/        committed outputs of `claims-risk run`
tests/          synthetic-data tests, including the label-leakage check
```

## License

MIT for the code. The data is CC0 and is downloaded from Kaggle, not redistributed here.
