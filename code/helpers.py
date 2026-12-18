# Paths and small functions used in more than one file.

from pathlib import Path

import numpy as np
import pandas as pd

# all paths start from the repository root (the folder above code/)
REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw"
FSO_VOTES_DIR = RAW_DIR / "fso_votes"
SWISSVOTES_DIR = RAW_DIR / "swissvotes"
REGIONAL_PORTRAITS_DIR = RAW_DIR / "fso_regional_portraits"
MUNICIPALITY_LIST_DIR = RAW_DIR / "fso_municipality_list"
SPATIAL_CLASSIFICATIONS_DIR = RAW_DIR / "fso_spatial_classifications"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
FIGURES_DIR = REPO_ROOT / "figures"


def weighted_mae(y_true, y_pred, weights=None):
    # mean absolute error, optionally weighted (here by number of voters)
    errors = np.abs(np.asarray(y_true) - np.asarray(y_pred))
    return np.average(errors, weights=weights)


def per_vote_mae(data, column):
    # weighted error of one model for each vote separately
    errors = {}
    for vote_id, vote in data.groupby("vote_id"):
        errors[vote_id] = weighted_mae(vote["deviation"], vote[column], vote["yes_no_votes"])
    return pd.Series(errors).rename_axis("vote_id")
