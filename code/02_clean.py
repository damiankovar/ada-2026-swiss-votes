"""Stage 2: build the municipal results table with the deviation, join Swissvotes,
build the municipal profile and join everything into the table used for modelling.

Input  (from 01_get_data.py):
    data/raw/fso_votes/*.json               FSO results, one file per voting day
    data/raw/swissvotes/swissvotes_dataset.csv
    data/raw/fso_regional_portraits/ts-x-21.03.01.csv      regional portraits 2021 (data of 2019)
    data/raw/fso_spatial_classifications/municipality_classifications_2021_01_01.csv
    data/raw/fso_municipality_list/municipality_changes_2010_2026.csv
Output:
    data/processed/votes.csv                one row per ballot measure (national result + Swissvotes info)
    data/processed/municipal_results.csv    one row per (ballot measure, municipality), with the deviation
    data/processed/municipal_profile.csv    one row per municipality (2026 structure), profile as of 2019
    data/processed/national_party_shares_2019.csv   national party shares, 2019 National Council election
    data/processed/model_table.csv          results + numeric recommendations + profile, tie-break
                                            questions removed; the input of 03_model.ipynb

deviation = municipal yes-share - national yes-share, in percentage points.
yes-share = yes votes / (yes + no votes) * 100, as the FSO computes it.

Notes on the FSO files (checked below, not just assumed):
- All files already use the municipal structure of 1 January 2026 ("voge" in
  the file's spatial_reference), so municipalities that merged since 2010 are
  already combined by the FSO. Harmonisation of the profile data comes later.
- Each canton lists its municipalities under "gemeinden". Zürich and Winterthur
  are ALSO split into counting districts under "zaehlkreise". We use only
  "gemeinden" (which hold the city totals) and check that the districts add up
  to the city total, so nothing is counted twice.
- Swiss voters abroad are counted in special units numbered 9000 and above
  (e.g. "ZH-Ausland-CH"). They are included in the national totals, so they
  stay in the national yes-share, but they are not municipalities and are
  removed from the municipal table.

Run from the repository root:  python code/02_clean.py
"""

import json

import pandas as pd

from helpers import (FSO_VOTES_DIR, MUNICIPALITY_LIST_DIR, PROCESSED_DIR, REGIONAL_PORTRAITS_DIR,
                     SPATIAL_CLASSIFICATIONS_DIR, SWISSVOTES_DIR)

ABROAD_UNIT_MIN_ID = 9000  # FSO numbers of real municipalities are all below this

# --- 1. Read the FSO files into one long table ---------------------------------

measure_rows = []       # one row per ballot measure: national result
unit_rows = []          # one row per (measure, municipality or abroad unit)
district_rows = []      # one row per (measure, counting district): only for the check
canton_rows = []        # one row per (measure, canton): only for the check

for path in sorted(FSO_VOTES_DIR.glob("*.json")):
    with open(path, encoding="utf-8") as f:
        day = json.load(f)
    date = pd.to_datetime(day["abstimmtag"], format="%Y%m%d")

    # Check that the file uses the 2026 municipal structure.
    structure = {s["spatial_unit"]: s["spatial_date"] for s in day["spatial_reference"]}
    assert structure["voge"] == "2026-01-01", f"{path.name}: municipal structure {structure['voge']}"

    for measure in day["schweiz"]["vorlagen"]:
        # Counting must be finished. "provisorisch" = counted, but not yet officially
        # validated by the Federal Council; we keep those and flag them.
        assert measure["vorlageBeendet"], f"{path.name}: counting not finished"
        fso_id = measure["vorlagenId"]
        national = measure["resultat"]
        measure_rows.append({
            "vote_date": date,
            "fso_vote_id": fso_id,
            "provisional": measure["provisorisch"],
            "national_yes_votes": national["jaStimmenAbsolut"],
            "national_no_votes": national["neinStimmenAbsolut"],
            "national_valid_votes": national["gueltigeStimmen"],
            "national_yes_pct_official": national["jaStimmenInProzent"],
        })
        for canton in measure["kantone"]:
            canton_rows.append({
                "fso_vote_id": fso_id,
                "canton_id": int(canton["geoLevelnummer"]),
                "canton_yes_votes": canton["resultat"]["jaStimmenAbsolut"],
                "canton_no_votes": canton["resultat"]["neinStimmenAbsolut"],
            })
            for unit in canton["gemeinden"]:
                r = unit["resultat"]
                unit_rows.append({
                    "fso_vote_id": fso_id,
                    "canton_id": int(canton["geoLevelnummer"]),
                    "canton_name": canton["geoLevelname"],
                    "municipality_id": int(unit["geoLevelnummer"]),
                    "municipality_name": unit["geoLevelname"],
                    "yes_votes": r["jaStimmenAbsolut"],
                    "no_votes": r["neinStimmenAbsolut"],
                    "valid_votes": r["gueltigeStimmen"],
                    "eligible_voters": r["anzahlStimmberechtigte"],
                })
            for district in canton.get("zaehlkreise", []):
                district_rows.append({
                    "fso_vote_id": fso_id,
                    "district_id": int(district["geoLevelnummer"]),
                    "district_name": district["geoLevelname"],
                    "parent_municipality_id": int(district["geoLevelParentnummer"]),
                    "yes_votes": district["resultat"]["jaStimmenAbsolut"],
                    "valid_votes": district["resultat"]["gueltigeStimmen"],
                })

measures = pd.DataFrame(measure_rows)
units = pd.DataFrame(unit_rows)
districts = pd.DataFrame(district_rows)
cantons = pd.DataFrame(canton_rows)
print(f"Read {len(measures)} ballot measures on {measures['vote_date'].nunique()} voting days, "
      f"{len(units)} municipality/abroad rows, {len(districts)} counting-district rows.")
provisional_days = measures.loc[measures["provisional"], "vote_date"].dt.strftime("%d.%m.%Y").unique()
print(f"Provisional (not yet officially validated) results: {measures['provisional'].sum()} measures, "
      f"on {', '.join(provisional_days)}. Kept, flagged in votes.csv.")

# --- 2. Checks on the raw numbers ------------------------------------------------

# 2a. Valid ballots vs. yes + no.
#     Normally valid ballots = yes + no. The exception is a voting day with an
#     initiative, a counter-proposal and a tie-break question: on one ballot paper
#     voters may answer some of the three questions and leave others blank, so for
#     each question yes + no can be smaller than the valid ballots. The FSO's own
#     yes percentage is yes / (yes + no), so we use yes + no as the denominator
#     everywhere ("yes_no_votes") and check that the exception happens only there.
measures["national_yes_no_votes"] = measures["national_yes_votes"] + measures["national_no_votes"]
units["yes_no_votes"] = units["yes_votes"] + units["no_votes"]
differs = measures["national_yes_no_votes"] != measures["national_valid_votes"]
measures["has_counter_proposal"] = measures.groupby("vote_date")["fso_vote_id"].transform(
    lambda ids: (ids % 10 != 0).any())  # FSO numbers not ending in 0 = initiative/counter-proposal/tie-break trio
assert (measures.loc[differs, "has_counter_proposal"]).all(), "yes + no != valid ballots on an ordinary measure"
units_differ = units["yes_no_votes"] != units["valid_votes"]
assert units.loc[units_differ, "fso_vote_id"].isin(measures.loc[measures["has_counter_proposal"], "fso_vote_id"]).all()
print(f"yes + no = valid ballots for every measure except {differs.sum()} measures from voting days with an "
      f"initiative, counter-proposal and tie-break question (FSO {', '.join(map(str, measures.loc[differs, 'fso_vote_id']))}); "
      f"there the yes-share uses yes + no, as the FSO does.")
measures = measures.drop(columns="has_counter_proposal")

# 2b. Counting districts are not double-counted.
#     (i) district numbers never appear among the municipality numbers, and
#     (ii) for every measure, the districts of a city add up exactly to that
#     city's row in "gemeinden". So the "gemeinden" list already contains the
#     full city result, and leaving the districts out loses nothing.
assert not set(districts["district_id"]) & set(units["municipality_id"]), "district ids overlap municipality ids"
district_sums = districts.groupby(["fso_vote_id", "parent_municipality_id"], as_index=False)[["yes_votes", "valid_votes"]].sum()
compare = district_sums.merge(
    units, left_on=["fso_vote_id", "parent_municipality_id"], right_on=["fso_vote_id", "municipality_id"],
    suffixes=("_districts", "_municipality"), how="left", validate="one_to_one",
)
assert compare["municipality_id"].notna().all(), "a district has no parent municipality row"
matches = ((compare["yes_votes_districts"] == compare["yes_votes_municipality"])
           & (compare["valid_votes_districts"] == compare["valid_votes_municipality"]))
parents = compare.groupby("municipality_name")["fso_vote_id"].count()
print(f"Counting districts: {districts['district_id'].nunique()} districts in {len(parents)} cities "
      f"({', '.join(parents.index)}). For {matches.sum()} of {len(compare)} (measure, city) pairs the districts "
      f"sum exactly to the city row.")
# Known error in the FSO file of 10 June 2018: the districts of the two measures
# (6180 and 6190) are swapped, i.e. the districts listed under one measure add up
# to the city result of the other. The city rows themselves are correct (they sum
# to the cantonal and national totals, checked in 2c). We check that every
# mismatch is such a swap, and report it. Districts are not used further.
mismatches = compare.loc[~matches]
# For each mismatch: look at the city's rows for the OTHER measures of the same day.
# If the districts add up to exactly one of them, the districts were filed under the
# wrong measure (a swap). Anything else stops the script.
for _, row in mismatches.iterrows():
    same_day = measures.loc[measures["vote_date"] == measures.loc[measures["fso_vote_id"] == row["fso_vote_id"], "vote_date"].iloc[0], "fso_vote_id"]
    city_rows = units[(units["municipality_id"] == row["municipality_id"]) & units["fso_vote_id"].isin(same_day)]
    swapped_with = city_rows.loc[(city_rows["yes_votes"] == row["yes_votes_districts"])
                                 & (city_rows["valid_votes"] == row["valid_votes_districts"]), "fso_vote_id"]
    assert len(swapped_with) == 1, f"districts of {row['municipality_name']} do not add up for measure {row['fso_vote_id']}"
    print(f"   FSO source error: districts of {row['municipality_name']} listed under measure {row['fso_vote_id']} "
          f"add up to measure {swapped_with.iloc[0]} (swapped). City row kept; districts not used.")

# 2c. Municipalities + abroad units add up to the official national totals,
#     and to each canton's official total.
unit_sums = units.groupby("fso_vote_id")[["yes_votes", "no_votes", "valid_votes"]].sum()
check = measures.set_index("fso_vote_id").join(unit_sums)
assert (check["yes_votes"] == check["national_yes_votes"]).all(), "yes votes do not sum to the national total"
assert (check["no_votes"] == check["national_no_votes"]).all(), "no votes do not sum to the national total"
# Valid ballots: on the counter-proposal days the municipal "valid" field holds
# yes + no for that question, while the national field holds valid ballots, so
# this comparison only makes sense for the other measures.
ordinary = check["national_yes_no_votes"] == check["national_valid_votes"]
assert (check.loc[ordinary, "valid_votes"] == check.loc[ordinary, "national_valid_votes"]).all()
print(f"National totals: for all {len(check)} measures, municipal + abroad yes and no votes sum exactly to the "
      f"official national totals (valid ballots too, for the {ordinary.sum()} ordinary measures).")

# Cantonal totals. The files list municipalities in their 2026 cantons, but give
# the cantonal totals as they were on the day. One municipality changed canton
# since 2010: Moutier (FSO no. 6831) moved from Bern (2) to Jura (26) on 1 Jan 2026.
# Before 2026 we therefore move Moutier back to Bern for this check only.
MOUTIER_ID, BERN_ID, JURA_ID = 6831, 2, 26
for_check = units.merge(measures[["fso_vote_id", "vote_date"]], on="fso_vote_id")
before_move = (for_check["municipality_id"] == MOUTIER_ID) & (for_check["vote_date"] < "2026-01-01")
assert (for_check.loc[for_check["municipality_id"] == MOUTIER_ID, "canton_id"] == JURA_ID).all()
for_check.loc[before_move, "canton_id"] = BERN_ID
canton_check = for_check.groupby(["fso_vote_id", "canton_id"])[["yes_votes", "no_votes"]].sum().join(
    cantons.set_index(["fso_vote_id", "canton_id"]), how="outer")
assert (canton_check["yes_votes"] == canton_check["canton_yes_votes"]).all(), "cantonal yes votes do not match"
assert (canton_check["no_votes"] == canton_check["canton_no_votes"]).all(), "cantonal no votes do not match"
print(f"Cantonal totals: all {len(canton_check)} (measure, canton) yes and no totals match exactly, after counting "
      f"Moutier in Bern for the {before_move.sum()} measures before its move to Jura on 1 Jan 2026. "
      f"In the output, Moutier is in Jura throughout (2026 structure).")

# --- 3. National yes-share (including Swiss abroad) --------------------------------

measures["national_yes_pct"] = 100 * measures["national_yes_votes"] / measures["national_yes_no_votes"]
# Our calculation must reproduce the FSO's published percentage.
assert (measures["national_yes_pct"] - measures["national_yes_pct_official"]).abs().max() < 1e-6
measures = measures.drop(columns="national_yes_pct_official")

# --- 4. Remove the Swiss-abroad units from the municipal table -------------------

is_abroad = units["municipality_id"] >= ABROAD_UNIT_MIN_ID
abroad_names = units.loc[is_abroad, "municipality_name"].str.lower()
# Every unit numbered 9000+ must be named as an abroad unit (German, French or Italian).
assert abroad_names.str.contains("ausland|étranger|estero").all()
abroad = units[is_abroad]
abroad_per_measure = abroad.groupby("fso_vote_id").size()
abroad_share = abroad.groupby("fso_vote_id")["valid_votes"].sum() / measures.set_index("fso_vote_id")["national_valid_votes"]
assert abroad_per_measure.index.nunique() == len(measures), "a measure has no abroad unit"
print(f"Swiss abroad: dropped {len(abroad)} rows ({abroad['municipality_id'].nunique()} different abroad units, "
      f"{abroad_per_measure.min()} to {abroad_per_measure.max()} per measure). "
      f"They hold {100 * abroad_share.min():.1f}% to {100 * abroad_share.max():.1f}% of the valid votes of a measure "
      f"(cantons that do not report them separately include them in a municipality).")
results = units.loc[~is_abroad].copy()

# --- 5. Municipal yes-share and deviation --------------------------------------------

no_votes_cast = results["yes_no_votes"] == 0
print(f"Dropped {no_votes_cast.sum()} rows because the municipality had 0 yes and 0 no votes (yes-share undefined).")
results = results.loc[~no_votes_cast].copy()

results = results.merge(measures[["fso_vote_id", "vote_date", "national_yes_pct"]], on="fso_vote_id", validate="many_to_one")
results["yes_pct"] = 100 * results["yes_votes"] / results["yes_no_votes"]
results["deviation"] = results["yes_pct"] - results["national_yes_pct"]

# --- 6. Swissvotes: policy area, type of measure, party recommendations ---------------

sv_columns = ["anr", "datum", "titel_kurz_d", "rechtsform", "d1e1",
              "p-fdp", "p-sps", "p-svp", "p-cvp", "p-mitte", "p-gps", "p-glp"]
sv = pd.read_csv(SWISSVOTES_DIR / "swissvotes_dataset.csv", sep=";", usecols=sv_columns, low_memory=False)
sv["vote_date_sv"] = pd.to_datetime(sv["datum"], format="%d.%m.%Y")

# Labels translated from the Swissvotes codebook (German PDF, 2025 edition).
POLICY_AREAS = {
    1: "State organisation", 2: "Foreign policy", 3: "Security policy", 4: "Economy",
    5: "Agriculture", 6: "Public finances", 7: "Energy", 8: "Transport and infrastructure",
    9: "Environment and living space", 10: "Social policy", 11: "Education and research",
    12: "Culture, religion, media",
}
MEASURE_TYPES = {
    1: "Mandatory referendum", 2: "Optional referendum", 3: "Popular initiative",
    4: "Direct counter-proposal", 5: "Tie-break question",
}
# Party recommendation codes. 9999 ("party did not exist") and "." ("unknown")
# become missing values.
RECOMMENDATIONS = {
    1: "yes", 2: "no", 3: "none", 4: "blank ballot", 5: "free vote",
    8: "prefer counter-proposal", 9: "prefer initiative",
}
PARTIES = {"p-fdp": "rec_fdp", "p-sps": "rec_sp", "p-svp": "rec_svp", "p-gps": "rec_greens", "p-glp": "rec_glp"}

for column in list(PARTIES) + ["p-cvp", "p-mitte"]:
    sv[column] = pd.to_numeric(sv[column], errors="coerce")  # "." -> missing

# Centre (CVP/Mitte): the CVP became Die Mitte (merging with the BDP) on 1 Jan 2021.
# Swissvotes records the CVP until then and Die Mitte afterwards, with 9999 for the
# party that did not exist yet / any more. We take whichever one existed.
cvp_exists = sv["p-cvp"].notna() & (sv["p-cvp"] != 9999)
mitte_exists = sv["p-mitte"].notna() & (sv["p-mitte"] != 9999)
assert not (cvp_exists & mitte_exists).any(), "a vote has both a CVP and a Mitte recommendation"
sv["p-centre"] = sv["p-cvp"].where(cvp_exists, sv["p-mitte"])
PARTIES["p-centre"] = "rec_centre"

swissvotes = pd.DataFrame({
    "vote_id": sv["anr"],
    "vote_date_sv": sv["vote_date_sv"],
    "title_de": sv["titel_kurz_d"],
    "measure_type": sv["rechtsform"].map(MEASURE_TYPES),
    "policy_area_code": sv["d1e1"],
    "policy_area": sv["d1e1"].map(POLICY_AREAS),
})
for sv_column, new_column in PARTIES.items():
    swissvotes[new_column] = sv[sv_column].map(RECOMMENDATIONS)  # 9999 and missing -> missing

# Join key: the Swissvotes number is the FSO number divided by 10
# (e.g. FSO 6310 = Swissvotes 631; FSO 5521 = Swissvotes 552.1).
measures["vote_id"] = (measures["fso_vote_id"] / 10).round(1)
swissvotes["vote_id"] = swissvotes["vote_id"].round(1)
votes = measures.merge(swissvotes, on="vote_id", how="left", validate="one_to_one", indicator=True)
unmatched = votes["_merge"] != "both"
assert not unmatched.any(), f"{unmatched.sum()} FSO measures not found in Swissvotes"
assert (votes["vote_date"] == votes["vote_date_sv"]).all(), "FSO and Swissvotes dates differ"
votes = votes.drop(columns=["_merge", "vote_date_sv"])
n_sv_period = ((swissvotes["vote_date_sv"] >= votes["vote_date"].min()) & (swissvotes["vote_date_sv"] <= votes["vote_date"].max())).sum()
print(f"Swissvotes: all {len(votes)} FSO measures matched (Swissvotes has {n_sv_period} measures in the same period).")

# --- 7. Final municipal table and quality checks ---------------------------------------

keep_from_votes = ["fso_vote_id", "vote_id", "measure_type", "policy_area"] + list(PARTIES.values())
results = results.merge(votes[keep_from_votes], on="fso_vote_id", validate="many_to_one")
results = results[[
    "vote_date", "vote_id", "canton_id", "canton_name", "municipality_id", "municipality_name",
    # valid_votes is left out: on counter-proposal days the municipal field means
    # yes + no, elsewhere valid ballots. yes_no_votes is defined the same way everywhere.
    "yes_votes", "no_votes", "yes_no_votes", "eligible_voters",
    "yes_pct", "national_yes_pct", "deviation",
    "measure_type", "policy_area", "rec_fdp", "rec_sp", "rec_svp", "rec_centre", "rec_greens", "rec_glp",
]].sort_values(["vote_date", "vote_id", "municipality_id"])

assert not results.duplicated(["vote_id", "municipality_id"]).any(), "duplicated (vote, municipality) rows"

core = ["vote_date", "vote_id", "municipality_id", "yes_votes", "no_votes", "yes_pct", "deviation", "policy_area", "measure_type"]
assert results[core].notna().all().all(), "unexpected missing values"
print("Missing party recommendations (party did not exist, or unknown), number of measures:")
print("   " + ", ".join(f"{c}: {votes[c].isna().sum()}" for c in PARTIES.values()))

per_vote = results.groupby("vote_id")["municipality_id"].nunique()
print(f"Municipalities per measure: min {per_vote.min()}, max {per_vote.max()}, "
      f"{results['municipality_id'].nunique()} different municipalities in total.")
# Municipalities that do not have a row for every measure. Because the cantonal
# totals match exactly (check 2c), their votes in the missing measures must be
# included in another municipality's row (to be investigated in the next phase).
n_measures = results["vote_id"].nunique()
coverage = results.groupby(["municipality_id", "municipality_name"]).agg(
    n_measures=("vote_id", "nunique"), first_date=("vote_date", "min"))
for (mid, name), row in coverage[coverage["n_measures"] < n_measures].iterrows():
    print(f"   {name} (FSO {mid}): only in {row['n_measures']} of {n_measures} measures, "
          f"first listed on {row['first_date']:%d.%m.%Y}.")

# --- 8. Save -----------------------------------------------------------------------------

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
votes = votes[[
    "vote_date", "vote_id", "fso_vote_id", "provisional", "title_de", "measure_type", "policy_area_code", "policy_area",
    "rec_fdp", "rec_sp", "rec_svp", "rec_centre", "rec_greens", "rec_glp",
    "national_yes_votes", "national_no_votes", "national_yes_no_votes", "national_valid_votes", "national_yes_pct",
]]
votes.to_csv(PROCESSED_DIR / "votes.csv", index=False, date_format="%Y-%m-%d")
results.to_csv(PROCESSED_DIR / "municipal_results.csv", index=False, date_format="%Y-%m-%d", float_format="%.4f")
for name in ["votes.csv", "municipal_results.csv"]:
    print(f"Saved data/processed/{name} ({(PROCESSED_DIR / name).stat().st_size / 1e6:.1f} MB)")
print(f"municipal_results: {len(results)} rows = {results['vote_id'].nunique()} measures x ~{per_vote.median():.0f} municipalities.")

# =====================================================================================
# Phase 2: municipal profile and the table used for modelling
# =====================================================================================

# --- 9. Ballot measures used in the analysis -------------------------------------------

# Tie-break questions ("Stichfrage": initiative or counter-proposal, if both are
# accepted) are not yes/no questions, so a "yes-share" has no clear meaning there.
# They are removed from the analysis tables (votes.csv and municipal_results.csv keep them).
is_tie_break = votes["measure_type"] == "Tie-break question"
print(f"\nTie-break questions removed from the analysis: {is_tie_break.sum()} measures")
for _, row in votes[is_tie_break].iterrows():
    print(f"   {row['vote_date']:%d.%m.%Y}  {row['vote_id']}  {row['title_de']}")
analysis_votes = votes.loc[~is_tie_break].copy()

# Party recommendations as numbers: yes = +1, no = -1, anything else = 0
# (free vote, no recommendation, blank ballot, party did not exist, unknown).
REC_TO_NUMBER = {"yes": 1, "no": -1}
print("Recommendations recoded to 0 (not yes or no), number of measures:")
for column in PARTIES.values():
    other = analysis_votes[column].fillna("missing")
    other = other[~other.isin(REC_TO_NUMBER)]
    print(f"   {column}: {len(other)} {({k: int(v) for k, v in other.value_counts().items()})}")
    analysis_votes[column] = analysis_votes[column].map(REC_TO_NUMBER).fillna(0).astype(int)

# --- 10. Municipal profile, 2019 data, municipal structure of 1 January 2021 -------------

# Codes confirmed in the labels file (ts-x-21.03.01_labels.ods, sheet INDICATORS).
# Only the shares under 20 and 65+ are used: the three age shares sum to 100%.
# Party shares: 2019 National Council election, % of votes.
PROFILE_INDICATORS = {
    "Ind_01_01": "population",          # residents, 2019
    "Ind_01_04": "share_age_0_19",      # % aged 0-19
    "Ind_01_06": "share_age_65_plus",   # % aged 65+
    "Ind_01_08": "share_foreign",       # % foreign nationals
    "Ind_14_01": "party_fdp",
    "Ind_14_02": "party_cvp",
    "Ind_14_07": "party_bdp",
    "Ind_14_03": "party_sp",
    "Ind_14_04": "party_svp",
    "Ind_14_06": "party_glp",
    "Ind_14_09": "party_greens",
}
portraits = pd.read_csv(REGIONAL_PORTRAITS_DIR / "ts-x-21.03.01.csv", sep=";", dtype=str)
portraits = portraits[portraits["INDICATORS"].isin(PROFILE_INDICATORS)].copy()
portraits["VALUE"] = pd.to_numeric(portraits["VALUE"])
assert (portraits["PERIOD_REF"] == "2019").all(), "a profile indicator is not from 2019"
# A value is missing exactly when its status is not "A" (normal value).
assert (portraits["VALUE"].isna() == (portraits["STATUS"] != "A")).all()

national_rows = portraits[portraits["CODE_REGION"] == "CH"].set_index("INDICATORS")["VALUE"].rename(PROFILE_INDICATORS)
portraits = portraits[portraits["CODE_REGION"] != "CH"]
profile = portraits.pivot(index="CODE_REGION", columns="INDICATORS", values="VALUE").rename(columns=PROFILE_INDICATORS)
profile.index = profile.index.astype(int)
profile.index.name = "municipality_id_2021"
status = portraits.pivot(index="CODE_REGION", columns="INDICATORS", values="STATUS").rename(columns=PROFILE_INDICATORS)
print(f"\nRegional portraits: {len(profile)} municipalities (structure of 1 Jan 2021).")
print("Missing values per variable (status M = not applicable, Q = confidential):")
for column in profile.columns:
    counts = status[column].value_counts()
    print(f"   {column}: {profile[column].isna().sum()} missing (M: {counts.get('M', 0)}, Q: {counts.get('Q', 0)})")

# Language region and urban/rural, from the FSO spatial classifications (same 2021 structure).
spatial = pd.read_csv(SPATIAL_CLASSIFICATIONS_DIR / "municipality_classifications_2021_01_01.csv")
spatial = spatial.set_index("BfsCode")
assert set(spatial.index) == set(profile.index), "portraits and spatial classifications list different municipalities"
URBAN_RURAL = {1: "urban", 2: "intermediate", 3: "rural"}          # STALAN2012
LANGUAGE_REGION = {1: "German", 2: "French", 3: "Italian", 4: "Romansh"}  # SPRGEB2016
profile["canton_2021"] = spatial["CantonId"]
profile["urban_rural"] = spatial["STALAN2012"].map(URBAN_RURAL)
profile["language_region"] = spatial["SPRGEB2016"].map(LANGUAGE_REGION)
assert profile[["urban_rural", "language_region"]].notna().all().all()

# Missing party shares. All of them have status M and follow one of two patterns:
# (a) the party had no list in that canton in 2019, so it is missing for every
#     municipality of the canton (e.g. the six cantons with one seat, elected by
#     majority vote). Its share of the vote there was 0, so we set 0.
# (b) a few tiny municipalities have no party data at all; they get the canton median.
party_columns = [c for c in profile.columns if c.startswith("party_")]
set_to_zero = 0
for column in party_columns:
    canton_all_missing = profile.groupby("canton_2021")[column].transform(lambda x: x.isna().all())
    set_to_zero += (canton_all_missing & profile[column].isna()).sum()
    profile.loc[canton_all_missing, column] = 0.0
still_missing = profile[party_columns].isna()
no_party_data = still_missing.all(axis=1)
assert (still_missing.any(axis=1) == no_party_data).all(), "a municipality has some but not all party shares missing"
names_2021 = spatial["Name"]
print(f"Party shares set to 0 because the party had no list in the canton: {set_to_zero} values.")
print(f"Municipalities without any party data, given the canton median: {no_party_data.sum()} "
      f"({', '.join(names_2021[no_party_data[no_party_data].index] + ' (' + no_party_data[no_party_data].index.astype(str) + ')')}).")
for column in party_columns:
    profile[column] = profile[column].fillna(profile.groupby("canton_2021")[column].transform("median"))
assert profile.notna().all().all(), "missing values left in the profile"

# Centre = CVP + BDP in 2019. They merged into Die Mitte in 2021; rec_centre also
# follows CVP until 2020 and Die Mitte afterwards.
profile["party_centre"] = profile["party_cvp"] + profile["party_bdp"]
profile = profile.drop(columns=["party_cvp", "party_bdp"])
national_rows["party_centre"] = national_rows["party_cvp"] + national_rows["party_bdp"]

# The FSO notes that the 2019 values of Verzasca, Lavertezzo and Cugnasco-Gerra (TI)
# are only approximate, because of territory changes in October 2020.
print("Note: FSO says the values for Verzasca (5399), Lavertezzo (5112) and Cugnasco-Gerra (5138) are approximate.")

# --- 11. Map the profile to the municipal structure of 2026 ------------------------------

# The vote results use the structure of 1 Jan 2026, the profile that of 1 Jan 2021.
# The FSO list of municipality changes gives, for every change, the old number
# (InitialCode) and the number of the municipality it became part of (TerminalCode).
# We apply the changes after 1 Jan 2021 in date order, so a municipality that
# merged twice is followed to its current number. Changes that keep the number
# (e.g. a new district, Moutier changing canton) need nothing.
changes = pd.read_csv(MUNICIPALITY_LIST_DIR / "municipality_changes_2010_2026.csv")
changes["date"] = pd.to_datetime(changes["MutationDate"], format="%d.%m.%Y")
later = changes[(changes["date"] > "2021-01-01") & (changes["InitialCode"] != changes["TerminalCode"])]
assert later.groupby("InitialCode")["TerminalCode"].nunique().max() == 1, "a municipality was split"
profile["municipality_id"] = profile.index
for date, step in later.groupby("date"):
    profile["municipality_id"] = profile["municipality_id"].replace(dict(zip(step["InitialCode"], step["TerminalCode"])))

current_ids = set(results["municipality_id"])
assert current_ids <= set(profile["municipality_id"]), "a municipality of the results has no profile"
# A few tiny municipalities still exist but never have their own row in the vote
# results: their votes are counted together with another municipality. With no
# result to attach to, they are dropped from the profile (and reported).
no_results = ~profile["municipality_id"].isin(current_ids)
population_2021_total = profile["population"].sum()
print(f"\nDropped {no_results.sum()} municipalities from the profile because they have no own row in any vote result "
      f"(counted with another municipality): "
      f"{', '.join(names_2021[profile.index[no_results]] + ' (' + profile.index[no_results].astype(str) + ')')}; "
      f"{profile.loc[no_results, 'population'].sum():,.0f} residents in total.")
dropped_population = profile.loc[no_results, "population"].sum()
profile = profile[~no_results]

# Combine merged municipalities: shares are averages weighted by 2019 population;
# for language region and urban/rural, the category of the part with most residents.
share_columns = [c for c in profile.columns if c.startswith(("share_", "party_"))]
weighted_sums = profile[share_columns].mul(profile["population"], axis=0).groupby(profile["municipality_id"]).sum()
population = profile.groupby("municipality_id")["population"].sum()
municipal_profile = weighted_sums.div(population, axis=0)
municipal_profile.insert(0, "population_2019", population)
largest_part = profile.sort_values("population").groupby("municipality_id").last()
municipal_profile["urban_rural"] = largest_part["urban_rural"]
municipal_profile["language_region"] = largest_part["language_region"]
municipal_profile["n_parts_2021"] = profile.groupby("municipality_id").size()

assert municipal_profile["population_2019"].sum() == profile["population"].sum(), "population lost when combining"
assert municipal_profile["population_2019"].sum() + dropped_population == population_2021_total
merged = municipal_profile["n_parts_2021"] > 1
mixed = profile.groupby("municipality_id")[["urban_rural", "language_region"]].nunique()
print(f"\nMunicipal structure: {len(profile)} municipalities (2021) -> {len(municipal_profile)} (2026). "
      f"{merged.sum()} current municipalities are combinations of {municipal_profile.loc[merged, 'n_parts_2021'].sum()} "
      f"municipalities of 2021. Population before and after: {profile['population'].sum():,.0f} (equal).")
print(f"   Parts with different categories (largest part used): urban/rural in {(mixed['urban_rural'] > 1).sum()}, "
      f"language region in {(mixed['language_region'] > 1).sum()} current municipalities.")

# Canton and name as in the results (2026 structure); flag the single-seat cantons,
# where party shares reflect one candidate race rather than party lists.
names = results.drop_duplicates("municipality_id").set_index("municipality_id")[["municipality_name", "canton_id", "canton_name"]]
municipal_profile = names.join(municipal_profile, validate="one_to_one")
SINGLE_SEAT_CANTONS = {4: "Uri", 6: "Obwalden", 7: "Nidwalden", 8: "Glarus", 15: "Appenzell A.Rh.", 16: "Appenzell I.Rh."}
municipal_profile["single_seat_canton"] = municipal_profile["canton_id"].isin(SINGLE_SEAT_CANTONS).astype(int)
print(f"Single-seat cantons (one National Council seat in 2019): {municipal_profile['single_seat_canton'].sum()} municipalities flagged.")
assert municipal_profile.notna().all().all()

# --- 12. Model table: results + numeric recommendations + profile -------------------------

# Rüti bei Lyssach and Jaberg have their own results only for part of the period
# (before that they were counted together with another municipality), so their
# history of gaps is incomplete. They stay in the table but are marked for exclusion.
EXCLUDED_FROM_MODEL = {422: "Rüti bei Lyssach", 868: "Jaberg"}

model_table = results[~results["vote_id"].isin(votes.loc[is_tie_break, "vote_id"])].drop(
    columns=["canton_name", "municipality_name"] + list(PARTIES.values()))
removed_rows = len(results) - len(model_table)
model_table = model_table.merge(analysis_votes[["vote_id"] + list(PARTIES.values())], on="vote_id", validate="many_to_one")
model_table = model_table.merge(municipal_profile.drop(columns=["municipality_name", "canton_id", "canton_name"]),
                                left_on="municipality_id", right_index=True, how="left", validate="many_to_one")
# Single-seat cantons are also excluded: there the 2019 "party shares" show who ran
# in one race between candidates, not party support (e.g. Glarus: SVP 0%, Centre
# about 62%), which would distort the party x recommendation interactions.
partial_history = model_table["municipality_id"].isin(EXCLUDED_FROM_MODEL)
single_seat = model_table["single_seat_canton"] == 1
model_table["exclude_from_model"] = (partial_history | single_seat).astype(int)

assert len(model_table) == len(results) - removed_rows
assert not model_table.duplicated(["vote_id", "municipality_id"]).any(), "duplicated (vote, municipality) rows"
assert model_table.notna().all().all(), "missing values in the model table"
excluded = model_table["exclude_from_model"] == 1
print(f"\nModel table: {len(model_table)} rows ({removed_rows} tie-break rows removed from {len(results)}), "
      f"{model_table['vote_id'].nunique()} measures, {model_table['municipality_id'].nunique()} municipalities, "
      f"no missing values, no duplicates.")
voters_total = model_table["yes_no_votes"].sum()
for label, mask in [(f"incomplete history ({', '.join(f'{n} ({i})' for i, n in EXCLUDED_FROM_MODEL.items())})", partial_history),
                    (f"single-seat cantons ({model_table.loc[single_seat, 'municipality_id'].nunique()} municipalities)", single_seat),
                    ("total", excluded)]:
    print(f"Marked exclude_from_model, {label}: {mask.sum()} rows ({100 * mask.mean():.2f}% of rows), "
          f"{100 * model_table.loc[mask, 'yes_no_votes'].sum() / voters_total:.2f}% of yes + no votes.")
print(f"Train (up to 2020): {(model_table['vote_date'] <= '2020-12-31').sum()} rows, "
      f"test (2021-2026): {(model_table['vote_date'] >= '2021-01-01').sum()} rows (before exclusions).")

# --- 13. Save ---------------------------------------------------------------------------

national_shares = national_rows[["party_fdp", "party_centre", "party_sp", "party_svp", "party_glp", "party_greens"]]
national_shares.rename_axis("party").reset_index(name="national_share_2019").to_csv(
    PROCESSED_DIR / "national_party_shares_2019.csv", index=False)
municipal_profile.rename_axis("municipality_id").reset_index().to_csv(
    PROCESSED_DIR / "municipal_profile.csv", index=False, float_format="%.4f")
model_table.to_csv(PROCESSED_DIR / "model_table.csv", index=False, date_format="%Y-%m-%d", float_format="%.4f")
for name in ["municipal_profile.csv", "national_party_shares_2019.csv", "model_table.csv"]:
    print(f"Saved data/processed/{name} ({(PROCESSED_DIR / name).stat().st_size / 1e6:.1f} MB)")

# --- 14. Extra analysis: cantonal party sections with their own recommendation -------------

# Swissvotes records, in columns pdev-<party>_<canton>, the cases where a cantonal party
# section recommended something different from its national party (codebook 2025, p. 24-26).
# An empty cell means "same as the national party, or unknown". Valais has two sections
# per party: VSo (Oberwallis, German-speaking) and VSr (Valais romand, French-speaking).
# Output: one row per (measure, section, party) with a different recommendation.
SECTION_CODES = {1: 1, 2: -1, 3: 0, 4: 0, 5: 0}   # yes, no, no recommendation, blank ballot, free vote
PDEV_PARTIES = {"fdp": "fdp", "sps": "sp", "svp": "svp", "gps": "greens", "glp": "glp", "cvp": "centre", "mitte": "centre"}
SECTIONS = ["ZH", "BE", "LU", "UR", "SZ", "OW", "NW", "GL", "ZG", "FR", "SO", "BS", "BL", "SH", "AR", "AI",
            "SG", "GR", "AG", "TG", "TI", "VD", "VS", "VSo", "VSr", "NE", "GE", "JU"]

sv_sections = pd.read_csv(SWISSVOTES_DIR / "swissvotes_dataset.csv", sep=";", low_memory=False)
sv_sections["vote_id"] = sv_sections["anr"].round(1)
sv_sections = sv_sections[sv_sections["vote_id"].isin(analysis_votes["vote_id"])].merge(
    analysis_votes[["vote_id", "vote_date"]], on="vote_id")

cantonal_rows = []
for column in sv_sections.columns:
    if not column.startswith("pdev-") or "_" not in column:
        continue
    party_code, section = column[len("pdev-"):].split("_", 1)
    section = "VSo" if section == "Vso" else section   # one column is spelled "Vso"
    if party_code not in PDEV_PARTIES or section not in SECTIONS:
        continue   # other parties, youth parties, women's sections
    for _, row in sv_sections[sv_sections[column].notna()].iterrows():
        # Centre: CVP sections until 2020, Mitte sections from 2021, as for the national recommendation.
        if party_code == "cvp" and row["vote_date"] >= pd.Timestamp("2021-01-01"):
            continue
        if party_code == "mitte" and row["vote_date"] < pd.Timestamp("2021-01-01"):
            continue
        code = int(float(row[column]))
        assert code in SECTION_CODES, f"{column}, vote {row['vote_id']}: unexpected code {code}"
        cantonal_rows.append({"vote_id": row["vote_id"], "section": section, "party": PDEV_PARTIES[party_code],
                              "cantonal_recommendation": SECTION_CODES[code]})
cantonal = pd.DataFrame(cantonal_rows)
assert not cantonal.duplicated(["vote_id", "section", "party"]).any(), "two recommendations for one section"
cantonal.sort_values(["vote_id", "party", "section"]).to_csv(PROCESSED_DIR / "cantonal_recommendations.csv", index=False)
print(f"\nCantonal sections with a different recommendation: {len(cantonal)} (measure, section, party) cases "
      f"on {cantonal['vote_id'].nunique()} of {len(analysis_votes)} measures. "
      f"Saved data/processed/cantonal_recommendations.csv")
