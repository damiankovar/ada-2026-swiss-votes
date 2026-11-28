"""Stage 2: build the municipal results table with the deviation and join Swissvotes.

Input  (from 01_get_data.py):
    data/raw/fso_votes/*.json               FSO results, one file per voting day
    data/raw/swissvotes/swissvotes_dataset.csv
Output:
    data/processed/votes.csv                one row per ballot measure (national result + Swissvotes info)
    data/processed/municipal_results.csv    one row per (ballot measure, municipality), with the deviation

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

from helpers import FSO_VOTES_DIR, PROCESSED_DIR, SWISSVOTES_DIR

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
abroad_valid = (units.loc[is_abroad].groupby("fso_vote_id")["valid_votes"].sum()
                .reindex(measures["fso_vote_id"], fill_value=0) / measures.set_index("fso_vote_id")["national_valid_votes"])
abroad_per_measure = units.loc[is_abroad].groupby("fso_vote_id").size().reindex(measures["fso_vote_id"], fill_value=0)
print(f"Swiss abroad: dropped {is_abroad.sum()} rows ({units.loc[is_abroad, 'municipality_id'].nunique()} "
      f"different abroad units, {abroad_per_measure.min()} to {abroad_per_measure.max()} per measure). "
      f"They hold {100 * abroad_valid.min():.1f}% to {100 * abroad_valid.max():.1f}% of the valid votes of a measure "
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
