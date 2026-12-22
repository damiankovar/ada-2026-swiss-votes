# Builds the clean tables in data/processed/ from the raw files.
# The main output is model_table.csv: one row per vote and municipality.
# gap (column "deviation") = municipal yes-share minus national yes-share, in points.
# Run from the repository root: python code/02_clean.py

import json

import pandas as pd

from helpers import (FSO_VOTES_DIR, PROCESSED_DIR, PROFILE, PROFILE_CATEGORIES, RECOMMENDATIONS,
                     REGIONAL_PORTRAITS_DIR, SPATIAL_CLASSIFICATIONS_DIR, SWISSVOTES_DIR, apply_mergers)

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# 1. Vote results

# The FSO already uses the municipalities of 1 January 2026 in all files, also for old votes.
vote_rows = []
town_rows = []
for path in sorted(FSO_VOTES_DIR.glob("*.json")):
    with open(path, encoding="utf-8") as f:
        day = json.load(f)
    for vote in day["schweiz"]["vorlagen"]:
        vote_rows.append({
            "vote_date": pd.to_datetime(day["abstimmtag"], format="%Y%m%d"),
            "fso_vote_id": vote["vorlagenId"],
            "provisional": vote["provisorisch"],
            "national_yes_votes": vote["resultat"]["jaStimmenAbsolut"],
            "national_no_votes": vote["resultat"]["neinStimmenAbsolut"],
            "national_valid_votes": vote["resultat"]["gueltigeStimmen"],
            "published_yes_pct": vote["resultat"]["jaStimmenInProzent"],
        })
        for canton in vote["kantone"]:
            for town in canton["gemeinden"]:
                town_rows.append({
                    "fso_vote_id": vote["vorlagenId"],
                    "canton_id": int(canton["geoLevelnummer"]),
                    "canton_name": canton["geoLevelname"],
                    "municipality_id": int(town["geoLevelnummer"]),
                    "municipality_name": town["geoLevelname"],
                    "yes_votes": town["resultat"]["jaStimmenAbsolut"],
                    "no_votes": town["resultat"]["neinStimmenAbsolut"],
                    "eligible_voters": town["resultat"]["anzahlStimmberechtigte"],
                })
votes = pd.DataFrame(vote_rows)
results = pd.DataFrame(town_rows)

# yes-share without blank and invalid votes, like the FSO
votes["national_yes_no_votes"] = votes["national_yes_votes"] + votes["national_no_votes"]
votes["national_yes_pct"] = 100 * votes["national_yes_votes"] / votes["national_yes_no_votes"]
results["yes_no_votes"] = results["yes_votes"] + results["no_votes"]

# check: same yes-share as published by the FSO
difference = (votes["national_yes_pct"] - votes["published_yes_pct"]).abs().max()
print("largest difference to the published yes-share:", round(difference, 6))
assert difference < 0.000001

# check: all rows together (with the Swiss abroad) give the national totals
totals = results.groupby("fso_vote_id")[["yes_votes", "no_votes"]].sum()
official = votes.set_index("fso_vote_id")
assert (totals["yes_votes"] == official["national_yes_votes"]).all()
assert (totals["no_votes"] == official["national_no_votes"]).all()

# Known error in the file of 10 June 2018. Zürich and Winterthur also have results
# by district, but here the districts of the two votes are swapped. The results of the cities are right,
# and I do not use the districts. The FSO corrected the file on 26 November 2026.
with open(FSO_VOTES_DIR / "sd-t-17-02-20180610-eidgAbstimmung.json", encoding="utf-8") as f:
    day = json.load(f)
district_rows = []
for vote in day["schweiz"]["vorlagen"]:
    for canton in vote["kantone"]:
        if "zaehlkreise" in canton:
            for district in canton["zaehlkreise"]:
                district_rows.append({"fso_vote_id": vote["vorlagenId"],
                                      "municipality_id": int(district["geoLevelParentnummer"]),
                                      "district_yes": district["resultat"]["jaStimmenAbsolut"]})
districts = pd.DataFrame(district_rows).groupby(["fso_vote_id", "municipality_id"]).sum().reset_index()
districts["other_vote"] = districts["fso_vote_id"].map({6180: 6190, 6190: 6180})

cities = results[["fso_vote_id", "municipality_id", "yes_votes"]]
districts = districts.merge(cities, on=["fso_vote_id", "municipality_id"])
cities = cities.rename(columns={"fso_vote_id": "other_vote", "yes_votes": "yes_other_vote"})
districts = districts.merge(cities, on=["other_vote", "municipality_id"])
swapped = districts["district_yes"] == districts["yes_other_vote"]
correct = districts["district_yes"] == districts["yes_votes"]
assert (swapped | correct).all()
print("city results with swapped districts on 10 June 2018:", swapped.sum())

# The Swiss abroad have their own rows, with numbers from 9000. They count for
# the national result, but they are not a municipality.
abroad = results["municipality_id"] >= 9000
print("rows of Swiss abroad removed:", abroad.sum())
results = results[~abroad]


# 2. Swissvotes: topic, type of vote and party recommendations

swissvotes = pd.read_csv(SWISSVOTES_DIR / "swissvotes_dataset.csv", sep=";", low_memory=False)
swissvotes = swissvotes.rename(columns={"anr": "vote_id"})

# meaning of the codes, from the Swissvotes codebook
policy_areas = {
    1: "State organisation", 2: "Foreign policy", 3: "Security policy", 4: "Economy",
    5: "Agriculture", 6: "Public finances", 7: "Energy", 8: "Transport and infrastructure",
    9: "Environment and living space", 10: "Social policy", 11: "Education and research",
    12: "Culture, religion, media"}
vote_types = {1: "Mandatory referendum", 2: "Optional referendum", 3: "Popular initiative",
              4: "Direct counter-proposal", 5: "Tie-break question"}
recommendations = {1: "yes", 2: "no", 3: "none", 4: "blank ballot", 5: "free vote",
                   8: "prefer counter-proposal", 9: "prefer initiative"}

topics = pd.DataFrame({
    "vote_id": swissvotes["vote_id"],
    "title_de": swissvotes["titel_kurz_d"],
    "measure_type": swissvotes["rechtsform"].map(vote_types),
    "policy_area_code": swissvotes["d1e1"],
    "policy_area": swissvotes["d1e1"].map(policy_areas),
})
parties = {"rec_fdp": "p-fdp", "rec_sp": "p-sps", "rec_svp": "p-svp", "rec_centre": "p-cvp",
           "rec_greens": "p-gps", "rec_glp": "p-glp"}
for column, source in parties.items():
    codes = pd.to_numeric(swissvotes[source], errors="coerce")  # "." means unknown
    topics[column] = codes.map(recommendations)  # 9999 (party did not exist) becomes missing
# the CVP became Die Mitte in 2021, so after that the recommendation is in another column
mitte = pd.to_numeric(swissvotes["p-mitte"], errors="coerce").map(recommendations)
topics["rec_centre"] = topics["rec_centre"].fillna(mitte)

# same vote, different number: FSO 6310 is 631 in Swissvotes
votes["vote_id"] = (votes["fso_vote_id"] / 10).round(1)
n_votes = len(votes)
votes = votes.merge(topics, on="vote_id")
assert len(votes) == n_votes

rec_columns = ["rec_fdp", "rec_sp", "rec_svp", "rec_centre", "rec_greens", "rec_glp"]
votes = votes[["vote_date", "vote_id", "fso_vote_id", "provisional", "title_de", "measure_type",
               "policy_area_code", "policy_area"] + rec_columns
              + ["national_yes_votes", "national_no_votes", "national_yes_no_votes",
                 "national_valid_votes", "national_yes_pct"]]
votes.to_csv(PROCESSED_DIR / "votes.csv", index=False)


# 3. Results with the gap

n_rows = len(results)
results = results.merge(votes, on="fso_vote_id")
assert len(results) == n_rows

results["yes_pct"] = 100 * results["yes_votes"] / results["yes_no_votes"]
results["deviation"] = results["yes_pct"] - results["national_yes_pct"]
results = results[["vote_date", "vote_id", "canton_id", "canton_name", "municipality_id",
                   "municipality_name", "yes_votes", "no_votes", "yes_no_votes",
                   "eligible_voters", "yes_pct", "national_yes_pct", "deviation",
                   "measure_type", "policy_area"] + rec_columns]
results = results.sort_values(["vote_date", "vote_id", "municipality_id"])
assert not results.duplicated(["vote_id", "municipality_id"]).any()
results.to_csv(PROCESSED_DIR / "municipal_results.csv", index=False, float_format="%.4f")

# not always the same: Jaberg and Rüti bei Lyssach have own results only since 2018 and 2021
per_vote = results.groupby("vote_id")["municipality_id"].count()
print("municipalities per vote:", per_vote.min(), "to", per_vote.max())


# 4. Municipal profile in 2019

# the names of the indicators are in the file ts-x-21.03.01_labels.ods
indicators = {
    "Ind_01_01": "population_2019", "Ind_01_04": "share_age_0_19",
    "Ind_01_06": "share_age_65_plus", "Ind_01_08": "share_foreign",
    "Ind_14_01": "party_fdp", "Ind_14_02": "party_cvp", "Ind_14_03": "party_sp",
    "Ind_14_04": "party_svp", "Ind_14_06": "party_glp", "Ind_14_07": "party_bdp",
    "Ind_14_09": "party_greens"}
portraits = pd.read_csv(REGIONAL_PORTRAITS_DIR / "ts-x-21.03.01.csv", sep=";", dtype=str)
portraits = portraits[portraits["INDICATORS"].isin(indicators)]
portraits["VALUE"] = pd.to_numeric(portraits["VALUE"])
profile = portraits.pivot(index="CODE_REGION", columns="INDICATORS", values="VALUE")
profile = profile.rename(columns=indicators)

# The row "CH" is Switzerland. CVP and BDP merged into Die Mitte in 2021,
# so I add them up to have one Centre party for the whole period.
national = profile.loc["CH"].copy()
national["party_centre"] = national["party_cvp"] + national["party_bdp"]
national = national[["party_fdp", "party_centre", "party_sp", "party_svp", "party_glp", "party_greens"]]
national = pd.DataFrame({"party": national.index, "national_share_2019": national.values})
national.to_csv(PROCESSED_DIR / "national_party_shares_2019.csv", index=False)

profile = profile.drop(index="CH")
profile.index = profile.index.astype(int)

# language region and urban/rural type
spatial = pd.read_csv(SPATIAL_CLASSIFICATIONS_DIR / "municipality_classifications_2021_01_01.csv",
                      index_col="BfsCode")
profile["canton"] = spatial["CantonId"]
profile["urban_rural"] = spatial["STALAN2012"].map({1: "urban", 2: "intermediate", 3: "rural"})
profile["language_region"] = spatial["SPRGEB2016"].map(
    {1: "German", 2: "French", 3: "Italian", 4: "Romansh"})

# Missing party shares have two reasons:
# - the party had no list in the canton: missing for the whole canton, so the share is 0
# - very small municipalities without any party data: I take the median of the canton
party_columns = ["party_fdp", "party_cvp", "party_sp", "party_svp", "party_glp", "party_bdp", "party_greens"]
print("missing party shares:")
print(profile[party_columns].isna().sum())
for column in party_columns:
    canton_median = profile.groupby("canton")[column].transform("median")
    profile[column] = profile[column].fillna(canton_median)
    profile[column] = profile[column].fillna(0)  # no median, because the whole canton is missing
profile["party_centre"] = profile["party_cvp"] + profile["party_bdp"]
profile = profile.drop(columns=["party_cvp", "party_bdp", "canton"])


# 5. Mergers: from the municipalities of 2021 to those of 2026

# The profile has the municipalities of 2021, the results those of 2026.
profile["municipality_id"] = profile.index
profile["municipality_id"] = apply_mergers(profile["municipality_id"], "2021-01-01")

# The share of a merged municipality is the average of its parts, weighted by population.
share_columns = ["share_age_0_19", "share_age_65_plus", "share_foreign", "party_fdp", "party_sp",
                 "party_svp", "party_glp", "party_greens", "party_centre"]
people = profile[["municipality_id", "population_2019"]].copy()
for column in share_columns:
    people[column] = profile[column] * profile["population_2019"]
merged = people.groupby("municipality_id").sum()
for column in share_columns:
    merged[column] = merged[column] / merged["population_2019"]
assert merged["population_2019"].sum() == profile["population_2019"].sum()

# An average makes no sense for categories: I take the one of the largest part.
largest = profile.sort_values("population_2019").groupby("municipality_id").last()
merged["urban_rural"] = largest["urban_rural"]
merged["language_region"] = largest["language_region"]
merged["n_parts_2021"] = profile.groupby("municipality_id").size()
print("municipalities of 2026 that come from a merger:", (merged["n_parts_2021"] > 1).sum())

# Five very small municipalities in Bern never have their own results (they are
# counted together with a neighbour), so they are lost in this merge.
towns = results[["municipality_id", "municipality_name", "canton_id", "canton_name"]]
towns = towns.drop_duplicates("municipality_id")
print("municipalities without own results:", len(merged) - len(towns))
municipal_profile = towns.merge(merged, on="municipality_id")
assert len(municipal_profile) == len(towns)

# UR, OW, NW, GL, AR and AI have only one seat in the National Council. The party shares there
# depend on who was a candidate (in Glarus the SVP has 0%), so they say little about the parties.
municipal_profile["single_seat_canton"] = municipal_profile["canton_id"].isin([4, 6, 7, 8, 15, 16]).astype(int)
municipal_profile.to_csv(PROCESSED_DIR / "municipal_profile.csv", index=False, float_format="%.4f")


# 6. Model table

# tie-break questions ask which of two proposals you prefer, so yes and no mean something else
model_table = results[results["measure_type"] != "Tie-break question"]
n_rows = len(model_table)
print("rows of tie-break questions removed:", len(results) - n_rows)

# recommendations as numbers: yes = 1, no = -1, 0 for a free vote or if unknown
numbers = model_table[rec_columns].copy()
model_table = model_table.drop(columns=rec_columns + ["canton_name", "municipality_name"])
for column in ["rec_fdp", "rec_sp", "rec_svp", "rec_greens", "rec_glp", "rec_centre"]:
    model_table[column] = numbers[column].map({"yes": 1, "no": -1}).fillna(0).astype(int)

model_table = model_table.merge(
    municipal_profile.drop(columns=["municipality_name", "canton_id", "canton_name"]), on="municipality_id")
assert len(model_table) == n_rows

# I do not use the single-seat cantons in the models. Rüti bei Lyssach (422) and Jaberg (868)
# are also out: they have their own results only since 2021 and 2018.
excluded = (model_table["single_seat_canton"] == 1) | model_table["municipality_id"].isin([422, 868])
model_table["exclude_from_model"] = excluded.astype(int)
print("rows not used in the models:", excluded.sum())

assert not model_table.duplicated(["vote_id", "municipality_id"]).any()
assert model_table.notna().all().all()
modelled = model_table[model_table["exclude_from_model"] == 0]

# the variables used by the models (the benchmark is calculated later, in 03)
model_variables = ["deviation", "yes_no_votes", "policy_area", "measure_type"] + PROFILE_CATEGORIES + RECOMMENDATIONS
model_variables = model_variables + [column for column in PROFILE if column != "benchmark"]
assert modelled[model_variables].notna().all().all()

# should be about 0: the gaps of the municipalities cancel out
weighted_gap = (modelled["deviation"] * modelled["yes_no_votes"]).sum() / modelled["yes_no_votes"].sum()
print("average gap of the modelled rows, weighted by voters:", round(weighted_gap, 2))
model_table.to_csv(PROCESSED_DIR / "model_table.csv", index=False, float_format="%.4f")


# 7. Cantonal party sections that disagree with their national party

# Swissvotes has one column per party and canton, for example pdev-svp_VD. It is only filled if
# the cantonal section recommended something else than the national party (empty can also mean unknown).
party_codes = {"fdp": "fdp", "sps": "sp", "svp": "svp", "gps": "greens", "glp": "glp",
               "cvp": "centre", "mitte": "centre"}
analysed = votes[votes["measure_type"] != "Tie-break question"]
sections = swissvotes.merge(analysed[["vote_id", "vote_date"]], on="vote_id")

rows = []
for column in swissvotes.columns:
    if not column.startswith("pdev-"):
        continue
    code, section = column.replace("pdev-", "").split("_")
    if code not in party_codes or section in ["Frauen", "frauen"]:
        continue  # small parties, youth parties and women's sections
    if section == "Vso":
        section = "VSo"  # Oberwallis, written differently for the FDP

    filled = sections[sections[column].notna()]
    # CVP until 2020, Mitte from 2021, like for the national party
    if code == "cvp":
        filled = filled[filled["vote_date"] < "2021-01-01"]
    if code == "mitte":
        filled = filled[filled["vote_date"] >= "2021-01-01"]

    for vote_id, value in zip(filled["vote_id"], filled[column]):
        recommendation = 0
        if float(value) == 1:
            recommendation = 1
        if float(value) == 2:
            recommendation = -1
        rows.append({"vote_id": vote_id, "section": section, "party": party_codes[code],
                     "cantonal_recommendation": recommendation})

cantonal = pd.DataFrame(rows).sort_values(["vote_id", "party", "section"])
cantonal.to_csv(PROCESSED_DIR / "cantonal_recommendations.csv", index=False)
