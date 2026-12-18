# Builds the clean tables in data/processed/ from the raw files.
# The main output is model_table.csv: one row per vote and municipality.
# gap (column "deviation") = municipal yes-share minus national yes-share, in points.
# Run from the repository root: python code/02_clean.py

import json

import pandas as pd

from helpers import (FSO_VOTES_DIR, MUNICIPALITY_LIST_DIR, PROCESSED_DIR,
                     REGIONAL_PORTRAITS_DIR, SPATIAL_CLASSIFICATIONS_DIR, SWISSVOTES_DIR)

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# 1. Vote results

# The files already use the municipalities of 1 January 2026.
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

# the yes-share is yes / (yes + no), like the FSO computes it
votes["national_yes_no_votes"] = votes["national_yes_votes"] + votes["national_no_votes"]
votes["national_yes_pct"] = 100 * votes["national_yes_votes"] / votes["national_yes_no_votes"]
results["yes_no_votes"] = results["yes_votes"] + results["no_votes"]

# check: our yes-share is the one published by the FSO
difference = (votes["national_yes_pct"] - votes["published_yes_pct"]).abs().max()
print("largest difference to the published yes-share:", round(difference, 6))
assert difference < 0.000001

# check: municipalities + Swiss abroad give the official national totals
totals = results.groupby("fso_vote_id")[["yes_votes", "no_votes"]].sum()
official = votes.set_index("fso_vote_id")
assert (totals["yes_votes"] == official["national_yes_votes"]).all()
assert (totals["no_votes"] == official["national_no_votes"]).all()

# check: the districts of Zürich and Winterthur add up to the city, but on 10 June 2018 to the other vote of that day
# (the FSO swapped the two votes in this file and corrected it on 26 November 2026; we do not use the districts)
with open(FSO_VOTES_DIR / "sd-t-17-02-20180610-eidgAbstimmung.json", encoding="utf-8") as f:
    day = json.load(f)
districts = {6180: {}, 6190: {}}
for vote in day["schweiz"]["vorlagen"]:
    for canton in vote["kantone"]:
        for district in canton.get("zaehlkreise", []):
            city = int(district["geoLevelParentnummer"])
            yes = districts[vote["vorlagenId"]].get(city, 0)
            districts[vote["vorlagenId"]][city] = yes + district["resultat"]["jaStimmenAbsolut"]
swapped = 0
for vote_id, other_id in [(6180, 6190), (6190, 6180)]:
    for city, yes in districts[vote_id].items():
        city_yes = results[results["municipality_id"] == city].set_index("fso_vote_id")["yes_votes"]
        assert yes in [city_yes[vote_id], city_yes[other_id]]
        swapped += yes == city_yes[other_id]
print("city results with swapped districts on 10 June 2018:", swapped)

# Swiss abroad are counted in units numbered 9000 and more.
# They stay in the national yes-share but are not municipalities.
abroad = results["municipality_id"] >= 9000
print("rows of Swiss abroad removed:", abroad.sum())
results = results[~abroad]


# 2. Swissvotes: topic, type of vote and party recommendations

swissvotes = pd.read_csv(SWISSVOTES_DIR / "swissvotes_dataset.csv", sep=";", low_memory=False)
swissvotes = swissvotes.rename(columns={"anr": "vote_id"})

# codes from the Swissvotes codebook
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
# 9999 means the party did not exist: it is not in the codes, so it becomes missing
parties = {"rec_fdp": "p-fdp", "rec_sp": "p-sps", "rec_svp": "p-svp", "rec_centre": "p-cvp",
           "rec_greens": "p-gps", "rec_glp": "p-glp"}
for column, source in parties.items():
    codes = pd.to_numeric(swissvotes[source], errors="coerce")
    topics[column] = codes.map(recommendations)
# the CVP became Die Mitte in 2021
mitte = pd.to_numeric(swissvotes["p-mitte"], errors="coerce").map(recommendations)
topics["rec_centre"] = topics["rec_centre"].fillna(mitte)

# the Swissvotes number is the FSO number divided by 10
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


# 4. Municipal profile in 2019

# meaning of the codes: see the labels file of the regional portraits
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

# the row "CH" holds the national values; Centre = CVP + BDP, which merged in 2021
national = profile.loc["CH"].copy()
national["party_centre"] = national["party_cvp"] + national["party_bdp"]
national = national[["party_fdp", "party_centre", "party_sp", "party_svp", "party_glp", "party_greens"]]
national.rename_axis("party").rename("national_share_2019").to_csv(
    PROCESSED_DIR / "national_party_shares_2019.csv")
profile = profile.drop(index="CH")
profile.index = profile.index.astype(int)

# language region and urban/rural type
spatial = pd.read_csv(SPATIAL_CLASSIFICATIONS_DIR / "municipality_classifications_2021_01_01.csv",
                      index_col="BfsCode")
profile["canton"] = spatial["CantonId"]
profile["urban_rural"] = spatial["STALAN2012"].map({1: "urban", 2: "intermediate", 3: "rural"})
profile["language_region"] = spatial["SPRGEB2016"].map(
    {1: "German", 2: "French", 3: "Italian", 4: "Romansh"})

# Missing party shares: a few tiny municipalities get the median of their canton.
# If the whole canton is missing, the party had no list there and the share is 0.
party_columns = [c for c in profile.columns if c.startswith("party_")]
print("missing party shares:")
print(profile[party_columns].isna().sum())
for column in party_columns:
    median = profile.groupby("canton")[column].transform("median")
    profile[column] = profile[column].fillna(median).fillna(0)
profile["party_centre"] = profile["party_cvp"] + profile["party_bdp"]
profile = profile.drop(columns=["party_cvp", "party_bdp", "canton"])


# 5. Mergers: from the municipalities of 2021 to those of 2026

changes = pd.read_csv(MUNICIPALITY_LIST_DIR / "municipality_changes_2010_2026.csv")
changes["date"] = pd.to_datetime(changes["MutationDate"], format="%d.%m.%Y")
changes = changes[(changes["date"] > "2021-01-01") & (changes["InitialCode"] != changes["TerminalCode"])]

# follow each municipality through the changes, in order of date
profile["municipality_id"] = profile.index
for _, change in changes.sort_values("date").iterrows():
    moved = profile["municipality_id"] == change["InitialCode"]
    profile.loc[moved, "municipality_id"] = change["TerminalCode"]

# shares of merged municipalities: average weighted by population
share_columns = [c for c in profile.columns if c.startswith(("share_", "party_"))]
weighted = profile[share_columns].multiply(profile["population_2019"], axis=0)
weighted["population_2019"] = profile["population_2019"]
merged = weighted.groupby(profile["municipality_id"]).sum()
merged[share_columns] = merged[share_columns].divide(merged["population_2019"], axis=0)
assert merged["population_2019"].sum() == profile["population_2019"].sum()

# categories: take those of the largest part
largest = profile.sort_values("population_2019").groupby("municipality_id").last()
merged["urban_rural"] = largest["urban_rural"]
merged["language_region"] = largest["language_region"]
merged["n_parts_2021"] = profile.groupby("municipality_id").size()
merged = merged[["population_2019"] + share_columns + ["urban_rural", "language_region", "n_parts_2021"]]
print("municipalities of 2026 that come from a merger:", (merged["n_parts_2021"] > 1).sum())

# Keep the municipalities with vote results. Five tiny ones in Bern have none,
# because their votes are counted with a neighbour.
towns = results[["municipality_id", "municipality_name", "canton_id", "canton_name"]]
towns = towns.drop_duplicates("municipality_id")
print("municipalities without own results:", len(merged) - len(towns))
municipal_profile = towns.merge(merged, on="municipality_id")
assert len(municipal_profile) == len(towns)

# UR, OW, NW, GL, AR and AI elect one person only, so their party shares
# show who was a candidate and not how strong the parties are
municipal_profile["single_seat_canton"] = municipal_profile["canton_id"].isin([4, 6, 7, 8, 15, 16]).astype(int)
municipal_profile.to_csv(PROCESSED_DIR / "municipal_profile.csv", index=False, float_format="%.4f")


# 6. Model table

# tie-break questions are not yes/no questions, so we leave them out
model_table = results[results["measure_type"] != "Tie-break question"]
n_rows = len(model_table)
print("rows of tie-break questions removed:", len(results) - n_rows)

# recommendations as numbers: yes = 1, no = -1, everything else = 0
numbers = model_table[rec_columns].copy()
model_table = model_table.drop(columns=rec_columns + ["canton_name", "municipality_name"])
for column in ["rec_fdp", "rec_sp", "rec_svp", "rec_greens", "rec_glp", "rec_centre"]:
    model_table[column] = numbers[column].map({"yes": 1, "no": -1}).fillna(0).astype(int)

model_table = model_table.merge(
    municipal_profile.drop(columns=["municipality_name", "canton_id", "canton_name"]), on="municipality_id")
assert len(model_table) == n_rows

# Not used in the models: the single-seat cantons, and Rüti bei Lyssach (422)
# and Jaberg (868), which have own results only since 2021 and 2018.
excluded = (model_table["single_seat_canton"] == 1) | model_table["municipality_id"].isin([422, 868])
model_table["exclude_from_model"] = excluded.astype(int)
print("rows not used in the models:", excluded.sum())

assert not model_table.duplicated(["vote_id", "municipality_id"]).any()
assert model_table.notna().all().all()
model_table.to_csv(PROCESSED_DIR / "model_table.csv", index=False, float_format="%.4f")


# 7. Cantonal party sections that disagree with their national party

# Swissvotes has one column per party and canton, for example pdev-svp_VD.
# It is empty if the section agrees with the national party or if nothing is known.
analysed = votes[votes["measure_type"] != "Tie-break question"]
sections = swissvotes.merge(analysed[["vote_id", "vote_date"]], on="vote_id")
sections = sections.melt(id_vars=["vote_id", "vote_date"], var_name="column", value_name="code",
                         value_vars=[c for c in swissvotes.columns if c.startswith("pdev-")])
sections = sections.dropna(subset="code")

names = sections["column"].str.replace("pdev-", "").str.split("_", expand=True)
sections["source"] = names[0]
sections["section"] = names[1].replace("Vso", "VSo")  # spelled differently for the FDP
sections["cantonal_recommendation"] = sections["code"].astype(float).map({1: 1, 2: -1}).fillna(0).astype(int)

# keep our six parties, without the women's sections; CVP until 2020, Mitte from 2021
sections["party"] = sections["source"].map({
    "fdp": "fdp", "sps": "sp", "svp": "svp", "gps": "greens", "glp": "glp", "cvp": "centre", "mitte": "centre"})
sections = sections[sections["party"].notna() & ~sections["section"].isin(["Frauen", "frauen"])]
after_2020 = sections["vote_date"] >= "2021-01-01"
too_late = (sections["source"] == "cvp") & after_2020
too_early = (sections["source"] == "mitte") & ~after_2020
sections = sections[~too_late & ~too_early]

sections = sections.sort_values(["vote_id", "party", "section"])
sections[["vote_id", "section", "party", "cantonal_recommendation"]].to_csv(
    PROCESSED_DIR / "cantonal_recommendations.csv", index=False)
