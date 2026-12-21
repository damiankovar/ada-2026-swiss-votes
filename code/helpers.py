# Paths and functions that I use in more than one file.

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import Ridge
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
BOUNDARIES_DIR = RAW_DIR / "fso_boundaries"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
FIGURES_DIR = REPO_ROOT / "figures"

# the neural network stops after a fixed number of rounds on purpose,
# so scikit-learn warns every time that it has not converged
warnings.filterwarnings("ignore", category=ConvergenceWarning)

PARTIES = ["fdp", "centre", "sp", "svp", "glp", "greens"]
VALIDATION_YEARS = [2016, 2017, 2018, 2019, 2020]
ALPHAS = [1, 10, 100, 1000, 10000, 100000, 1000000]  # tested penalties for ridge

# names of the variables used in the models
PROFILE = ["benchmark", "share_age_0_19", "share_age_65_plus", "share_foreign",
           "party_fdp", "party_centre", "party_sp", "party_svp", "party_glp", "party_greens"]
PROFILE_CATEGORIES = ["language_region", "urban_rural"]
RECOMMENDATIONS = ["rec_fdp", "rec_centre", "rec_sp", "rec_svp", "rec_glp", "rec_greens"]
PARTY_X_REC = ["fdp_x_rec", "centre_x_rec", "sp_x_rec", "svp_x_rec", "glp_x_rec", "greens_x_rec"]
TOPIC = ["policy_area", "measure_type", "language_x_area", "urban_x_area"]


def apply_mergers(ids, start_date):
    # Replaces the numbers of municipalities that merged after start_date (until 1 January 2026).
    # I go through the changes by date, because some municipalities merged more than once.
    changes = pd.read_csv(MUNICIPALITY_LIST_DIR / "municipality_changes_2010_2026.csv")
    changes["date"] = pd.to_datetime(changes["MutationDate"], format="%d.%m.%Y")
    changes = changes[(changes["date"] > start_date) & (changes["InitialCode"] != changes["TerminalCode"])]
    ids = ids.copy()
    for _, change in changes.sort_values("date").iterrows():
        ids[ids == change["InitialCode"]] = change["TerminalCode"]
    return ids


def load_model_data():
    data = pd.read_csv(PROCESSED_DIR / "model_table.csv", parse_dates=["vote_date"])
    data = data[data["exclude_from_model"] == 0].reset_index(drop=True)

    data["period"] = "train (2012-2020)"
    data.loc[data["vote_date"] < "2012-01-01", "period"] = "history only (2010-2011)"
    data.loc[data["vote_date"] >= "2021-01-01", "period"] = "test (2021-2026)"

    # Interaction party x recommendation. Example: the SVP is 20 points stronger here
    # than in Switzerland: +20 if the SVP says yes, -20 if it says no.
    national = pd.read_csv(PROCESSED_DIR / "national_party_shares_2019.csv", index_col="party")
    for party in PARTIES:
        national_share = national.loc["party_" + party, "national_share_2019"]
        data[party + "_strength"] = data["party_" + party] - national_share
        data[party + "_x_rec"] = data[party + "_strength"] * data["rec_" + party]

    # the other interactions are just combined categories, e.g. "French | Agriculture"
    data["language_x_area"] = data["language_region"] + " | " + data["policy_area"]
    data["urban_x_area"] = data["urban_rural"] + " | " + data["policy_area"]
    return data


def past_average(data, groups):
    # Average gap in all earlier votes of the same group (e.g. the same municipality).
    # I first sum the gaps per day, because votes of the same day must not see each other.
    days = data.groupby(groups + ["vote_date"])["deviation"].agg(["sum", "count"]).reset_index()

    # running total minus the day itself = only the days before
    total_gap = days.groupby(groups)["sum"].cumsum() - days["sum"]
    total_votes = days.groupby(groups)["count"].cumsum() - days["count"]
    days["past_gap"] = total_gap / total_votes
    days["past_votes"] = total_votes

    days = days.drop(columns=["sum", "count"])
    return data.merge(days, on=groups + ["vote_date"], how="left")


def closest_votes(votes, vote_id, k, last_date=None):
    # The k earlier votes where the parties recommended almost the same.
    # votes has one row per vote. With last_date, only votes before that date can be used.
    earlier = votes[votes["vote_date"] < votes.loc[vote_id, "vote_date"]].copy()
    if last_date is not None:
        earlier = earlier[earlier["vote_date"] < last_date]

    # distance = sum of squared differences between the six recommendations
    earlier["distance"] = 0
    for column in RECOMMENDATIONS:
        difference = earlier[column] - votes.loc[vote_id, column]
        earlier["distance"] = earlier["distance"] + difference ** 2

    # closest votes first, and the most recent ones first if the distance is the same
    earlier = earlier.sort_values(["distance", "vote_date"], ascending=[True, False])
    return earlier.head(k)


def similar_votes(data, k, last_date=None):
    # Average gap of each municipality in the k closest earlier votes.
    votes = data.drop_duplicates("vote_id").set_index("vote_id")
    gaps = data.pivot(index="municipality_id", columns="vote_id", values="deviation")

    predictions = []
    for vote_id in votes.index:
        closest = closest_votes(votes, vote_id, k, last_date)
        if len(closest) == 0:
            continue  # the first voting day has no earlier votes
        prediction = pd.DataFrame({"prediction": gaps[closest.index].mean(axis=1)}).reset_index()
        prediction["vote_id"] = vote_id
        predictions.append(prediction)

    predictions = pd.concat(predictions)
    rows = data[["vote_id", "municipality_id"]]
    return rows.merge(predictions, on=["vote_id", "municipality_id"], how="left")["prediction"]


def average_distance(data, k):
    # How similar are the k closest earlier votes? 0 = all parties recommended the same.
    votes = data.drop_duplicates("vote_id").set_index("vote_id")
    distances = {}
    for vote_id in votes.index:
        distances[vote_id] = closest_votes(votes, vote_id, k)["distance"].mean()
    return pd.Series(distances)


def make_model(estimator, numeric, categories):
    # The scaling is inside the pipeline, so it is learned on the training data only.
    encode = ColumnTransformer([
        ("numeric", "passthrough", numeric),
        ("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categories)])
    return Pipeline([("encode", encode), ("scale", StandardScaler()), ("model", estimator)])


def fit_model(model, data):
    # Big municipalities count more. I divide the weights by their mean: with the raw
    # numbers of voters the errors are so large that the ridge penalty has no effect.
    weights = data["yes_no_votes"] / data["yes_no_votes"].mean()
    model = clone(model)  # a new copy, so that the same model can be fitted several times
    model.fit(data, data["deviation"], model__sample_weight=weights)
    return model


def cv_errors(model, train):
    # Predict each validation year with a model trained on the years before.
    # A normal random split would put the same vote in both parts.
    year = train["vote_date"].dt.year
    errors = []
    for validation_year in VALIDATION_YEARS:
        before = train[year < validation_year]
        check = train[year == validation_year]
        fitted = fit_model(model, before)
        error = weighted_mae(check["deviation"], fitted.predict(check), check["yes_no_votes"])
        errors.append(error)
    return errors


def ridge_cv(numeric, categories, train):
    # Validation errors of ridge: one row per alpha, one column per year and the mean.
    cv = pd.DataFrame(columns=VALIDATION_YEARS, dtype=float)
    for alpha in ALPHAS:
        model = make_model(Ridge(alpha=alpha), numeric, categories)
        cv.loc[alpha] = cv_errors(model, train)
    cv["mean"] = cv.mean(axis=1)
    return cv


def weighted_mae(y_true, y_pred, weights=None):
    # mean absolute error in points; without weights every municipality counts the same
    errors = np.abs(np.asarray(y_true) - np.asarray(y_pred))
    return np.average(errors, weights=weights)


def weighted_variance(values, weights):
    # variance where big municipalities count more
    mean = np.average(values, weights=weights)
    return np.average((values - mean) ** 2, weights=weights)


def weighted_r2(y_true, y_pred, weights):
    # share of the weighted variance of the gap that the model explains
    squared_error = np.average((y_true - y_pred) ** 2, weights=weights)
    return 1 - squared_error / weighted_variance(y_true, weights)


def per_vote_mae(data, column):
    # weighted error of one model, separately for each vote
    errors = {}
    for vote_id, vote in data.groupby("vote_id"):
        errors[vote_id] = weighted_mae(vote["deviation"], vote[column], vote["yes_no_votes"])
    errors = pd.Series(errors)
    errors.index.name = "vote_id"
    return errors


def compare_models(data, names):
    # One row per model. names: column with the predictions -> name in the table.
    train = data[data["period"] == "train (2012-2020)"]
    test = data[data["period"] == "test (2021-2026)"]
    # rounded, because otherwise two models with the same predictions differ by tiny rounding errors
    benchmark = per_vote_mae(test, "benchmark").round(6)
    ridge = per_vote_mae(test, "model3").round(6)
    n_votes = len(benchmark)

    rows = []
    for column in names:
        errors = per_vote_mae(test, column).round(6)
        better_than_benchmark = (errors < benchmark).sum()
        better_than_ridge = (errors < ridge).sum()
        row = {
            "model": names[column],
            "train MAE weighted": weighted_mae(train["deviation"], train[column], train["yes_no_votes"]),
            "train MAE unweighted": weighted_mae(train["deviation"], train[column]),
            "test MAE weighted": weighted_mae(test["deviation"], test[column], test["yes_no_votes"]),
            "test MAE unweighted": weighted_mae(test["deviation"], test[column]),
            "test R2 weighted": weighted_r2(test["deviation"], test[column], test["yes_no_votes"]),
            "test votes better than benchmark": f"{better_than_benchmark} of {n_votes}",
            "test votes better than ridge": f"{better_than_ridge} of {n_votes}"}
        # comparing a model with itself makes no sense
        if column == "benchmark":
            row["test votes better than benchmark"] = ""
            row["test votes better than ridge"] = ""
        if column == "model3":
            row["test votes better than ridge"] = ""
        rows.append(row)
    return pd.DataFrame(rows).set_index("model")


def bootstrap(test, first, second):
    # Difference in weighted error between two models, with a 95% interval.
    # I draw whole votes and not single rows, because all municipalities
    # of a vote are affected by the same surprises.
    weights = test["yes_no_votes"]
    error_first = weights * (test["deviation"] - test[first]).abs()
    error_second = weights * (test["deviation"] - test[second]).abs()

    # totals per vote
    total_first = error_first.groupby(test["vote_id"]).sum()
    total_second = error_second.groupby(test["vote_id"]).sum()
    difference = (total_first - total_second).to_numpy()
    voters = weights.groupby(test["vote_id"]).sum().to_numpy()

    rng = np.random.default_rng(2026)
    n_votes = len(voters)
    results = []
    for i in range(2000):
        drawn = rng.integers(0, n_votes, n_votes)  # positions of the drawn votes
        results.append(difference[drawn].sum() / voters[drawn].sum())

    return {"estimate (points)": difference.sum() / voters.sum(),
            "95% interval, low": np.quantile(results, 0.025),
            "95% interval, high": np.quantile(results, 0.975)}


def bootstrap_table(test, pairs, names):
    # one row for each pair of models, with the result of the bootstrap
    rows = []
    for first, second in pairs:
        row = {"difference": names[first] + " minus " + names[second]}
        row.update(bootstrap(test, first, second))
        rows.append(row)
    return pd.DataFrame(rows).set_index("difference")
