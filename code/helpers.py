"""Small things used by more than one script: folder paths and download settings."""

from pathlib import Path

# The repository root is the folder above code/. Building every path from here
# means the scripts work no matter where the repository is cloned.
REPO_ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = REPO_ROOT / "data" / "raw"
FSO_VOTES_DIR = RAW_DIR / "fso_votes"
SWISSVOTES_DIR = RAW_DIR / "swissvotes"
REGIONAL_PORTRAITS_DIR = RAW_DIR / "fso_regional_portraits"
MUNICIPALITY_LIST_DIR = RAW_DIR / "fso_municipality_list"
SPATIAL_CLASSIFICATIONS_DIR = RAW_DIR / "fso_spatial_classifications"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
FIGURES_DIR = REPO_ROOT / "figures"

# opendata.swiss refuses requests that do not say who they come from (it answers
# "403 Forbidden"), so every request sends this generic, descriptive name.
HTTP_HEADERS = {"User-Agent": "ada-2026-swiss-votes (student project, HEC Lausanne)"}


# --- Evaluation (used in 03_model.ipynb and 04_figures.ipynb) ---------------------------

def weighted_mae(y_true, y_pred, weights=None):
    """Mean absolute error. With weights (number of yes + no votes), a municipality
    with 10,000 voters counts 100 times as much as one with 100 voters."""
    import numpy as np
    errors = np.abs(np.asarray(y_true) - np.asarray(y_pred))
    if weights is None:
        return errors.mean()
    return np.average(errors, weights=np.asarray(weights))


def per_vote_mae(table, prediction_column, target_column="deviation", weight_column="yes_no_votes"):
    """Voter-weighted mean absolute error separately for every vote: one number per vote_id."""
    return table.groupby("vote_id").apply(
        lambda vote: weighted_mae(vote[target_column], vote[prediction_column], vote[weight_column]),
        include_groups=False)
