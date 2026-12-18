# Paths and functions used in more than one file.

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.exceptions import ConvergenceWarning
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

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

PARTIES = ["fdp", "centre", "sp", "svp", "glp", "greens"]
VALIDATION_YEARS = [2016, 2017, 2018, 2019, 2020]

# features
PROFILE = ["benchmark", "share_age_0_19", "share_age_65_plus", "share_foreign"] + ["party_" + p for p in PARTIES]
PROFILE_CATEGORIES = ["language_region", "urban_rural"]
PARTY_X_REC = [p + "_x_rec" for p in PARTIES]
TOPIC = ["policy_area", "measure_type", "language_x_area", "urban_x_area"]


# Data

def load_model_data():
    # model table without the excluded municipalities, with period and interactions
    data = pd.read_csv(PROCESSED_DIR / "model_table.csv", parse_dates=["vote_date"])
    data = data[data["exclude_from_model"] == 0].reset_index(drop=True)

    data["period"] = "train (2012-2020)"
    data.loc[data["vote_date"] < "2012-01-01", "period"] = "history only (2010-2011)"
    data.loc[data["vote_date"] >= "2021-01-01", "period"] = "test (2021-2026)"

    # local party share minus national share, times the recommendation of the party
    national = pd.read_csv(PROCESSED_DIR / "national_party_shares_2019.csv", index_col="party")
    for p in PARTIES:
        data[p + "_strength"] = data["party_" + p] - national.loc["party_" + p, "national_share_2019"]
        data[p + "_x_rec"] = data[p + "_strength"] * data["rec_" + p]
    data["language_x_area"] = data["language_region"] + " | " + data["policy_area"]
    data["urban_x_area"] = data["urban_rural"] + " | " + data["policy_area"]
    return data


def past_average(data, groups):
    # average gap in all earlier votes of the same group
    # votes of the same day are not used, because their results come out together
    days = data.groupby(groups + ["vote_date"])["deviation"].agg(["sum", "count"]).reset_index()
    by_group = days.groupby(groups)
    days["past_votes"] = by_group["count"].cumsum() - days["count"]
    days["past_gap"] = (by_group["sum"].cumsum() - days["sum"]) / days["past_votes"]
    days = days[groups + ["vote_date", "past_gap", "past_votes"]]
    return data.merge(days, on=groups + ["vote_date"], how="left")


def similar_votes(data, k, last_date="2100-01-01"):
    # average gap in the k earlier votes with the most similar party recommendations
    # (if two votes are equally similar, the more recent one comes first)
    recs = ["rec_" + p for p in PARTIES]
    votes = data.drop_duplicates("vote_id").set_index("vote_id")
    gaps = data.pivot(index="municipality_id", columns="vote_id", values="deviation")
    predictions = []
    for vote_id, vote in votes.iterrows():
        earlier = votes[(votes["vote_date"] < vote["vote_date"]) & (votes["vote_date"] < last_date)].copy()
        if len(earlier) == 0:
            continue
        earlier["distance"] = 0
        for rec in recs:
            earlier["distance"] += (earlier[rec] - vote[rec]) ** 2
        earlier = earlier.sort_values(["distance", "vote_date"], ascending=[True, False])
        prediction = gaps[earlier.index[:k]].mean(axis=1).rename("prediction").reset_index()
        prediction["vote_id"] = vote_id
        predictions.append(prediction)
    result = data[["vote_id", "municipality_id"]].merge(
        pd.concat(predictions), on=["vote_id", "municipality_id"], how="left")
    return result["prediction"]


# Models

def make_model(estimator, numeric, categories):
    # categories become 0/1 columns, then everything is standardised
    encode = ColumnTransformer([
        ("numeric", "passthrough", numeric),
        ("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categories)])
    return Pipeline([("encode", encode), ("scale", StandardScaler()), ("model", estimator)])


def fit(model, data):
    # weights = number of voters, divided by their mean (otherwise alpha has no effect)
    weights = data["yes_no_votes"] / data["yes_no_votes"].mean()
    with warnings.catch_warnings():
        # the network stops after a fixed number of rounds, so it always gives this warning
        warnings.simplefilter("ignore", ConvergenceWarning)
        return clone(model).fit(data, data["deviation"], model__sample_weight=weights)


def cv_errors(model, train):
    # validate on each year, trained only on the years before
    year = train["vote_date"].dt.year
    errors = []
    for y in VALIDATION_YEARS:
        fitted = fit(model, train[year < y])
        check = train[year == y]
        errors.append(weighted_mae(check["deviation"], fitted.predict(check), check["yes_no_votes"]))
    return errors


# Evaluation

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


def compare_models(data, names):
    # errors on train and test, and number of test votes better than benchmark and ridge
    train = data[data["period"] == "train (2012-2020)"]
    test = data[data["period"] == "test (2021-2026)"]
    benchmark = per_vote_mae(test, "benchmark")
    ridge = per_vote_mae(test, "model3")
    rows = []
    for column, name in names.items():
        errors = per_vote_mae(test, column)
        rows.append({
            "model": name,
            "train MAE weighted": weighted_mae(train["deviation"], train[column], train["yes_no_votes"]),
            "train MAE unweighted": weighted_mae(train["deviation"], train[column]),
            "test MAE weighted": weighted_mae(test["deviation"], test[column], test["yes_no_votes"]),
            "test MAE unweighted": weighted_mae(test["deviation"], test[column]),
            "test votes better than benchmark": f"{(errors < benchmark).sum()} of {len(errors)}",
            "test votes better than ridge": f"{(errors < ridge).sum()} of {len(errors)}",
        })
        # no comparison of a model with itself (or of the benchmark with ridge)
        if column == "benchmark":
            rows[-1]["test votes better than benchmark"] = ""
        if column in ["benchmark", "model3"]:
            rows[-1]["test votes better than ridge"] = ""
    return pd.DataFrame(rows).set_index("model")


def bootstrap(test, first, second):
    # error of the first model minus error of the second, with a 95% interval
    # we draw whole votes, because the municipalities of one vote are not independent
    weights = test["yes_no_votes"]
    error1 = (weights * (test["deviation"] - test[first]).abs()).groupby(test["vote_id"]).sum()
    error2 = (weights * (test["deviation"] - test[second]).abs()).groupby(test["vote_id"]).sum()
    difference = (error1 - error2).to_numpy()
    voters = weights.groupby(test["vote_id"]).sum().to_numpy()

    rng = np.random.default_rng(2026)
    results = []
    for i in range(2000):
        drawn = rng.integers(0, len(voters), len(voters))
        results.append(difference[drawn].sum() / voters[drawn].sum())
    return {"estimate (points)": difference.sum() / voters.sum(),
            "95% interval, low": np.quantile(results, 0.025),
            "95% interval, high": np.quantile(results, 0.975)}
