"""Download, verify and load the Kaggle Healthcare Provider Fraud Detection files (CC0)."""

from __future__ import annotations

import hashlib
import logging
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

URL = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "rohitrox/healthcare-provider-fraud-detection-analysis"
)
SHA256 = "44777f304bf8a93c3ef7ed2bfcb0a568950c30b85a24336f99abaaad8f646f87"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(out: Path) -> Path:
    """Fetch the public archive, check its hash, and extract the eight CSVs into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "healthcare-provider-fraud.zip"
    if not archive.is_file():
        log.info("downloading %s", URL)
        urllib.request.urlretrieve(URL, archive)
    digest = sha256(archive)
    if digest != SHA256:
        raise ValueError(f"{archive} has sha256 {digest}, expected {SHA256}")
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if Path(name).name != name or not name.endswith(".csv"):
                raise ValueError(f"unexpected member {name!r} in archive")
        z.extractall(out)
    log.info("extracted to %s", out)
    return out


def _read(raw: Path, prefix: str) -> pd.DataFrame:
    matches = sorted(raw.glob(f"{prefix}-*.csv"))
    if len(matches) != 1:
        raise FileNotFoundError(f"expected one {prefix}-*.csv in {raw}; run `claims-risk download`")
    return pd.read_csv(matches[0])


def load(raw: Path) -> dict[str, pd.DataFrame]:
    """Labels for the train providers; claims and beneficiaries from both splits.

    The Kaggle test split has no public labels, but its claims are kept: an auditor sees every
    claim at scoring time, so they may shape the label-free provider network.
    """
    labels = _read(raw, "Train")
    labels = pd.DataFrame(
        {"Provider": labels["Provider"], "fraud": (labels["PotentialFraud"] == "Yes").astype(int)}
    )
    claims = []
    for split in ("Train", "Test"):
        for kind in ("Inpatient", "Outpatient"):
            df = _read(raw, f"{split}_{kind}data")
            df["inpatient"] = int(kind == "Inpatient")
            claims.append(df)
    benes = pd.concat([_read(raw, f"{s}_Beneficiarydata") for s in ("Train", "Test")])
    return {
        "labels": labels,
        "claims": pd.concat(claims, ignore_index=True),
        "benes": benes.drop_duplicates("BeneID").reset_index(drop=True),
    }
