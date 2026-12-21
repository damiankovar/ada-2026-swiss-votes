# Data dictionary

This document explains the tables in `data/processed/`, for someone who has never seen them. Sections 1 and 2 describe the two basic tables, section 4 the other tables built by `code/02_clean.py`, and section 5 the outputs of the models. Every number below was read from the files themselves.

## Some terms first

- **Ballot measure:** one question put to the Swiss people, such as a popular initiative or a law. Several measures are often voted on the same day.
- **Voting day:** a date on which one or more ballot measures were voted on.
- **FSO:** the Swiss Federal Statistical Office, the source of the vote counts.
- **Swissvotes:** a public database (Année Politique Suisse, University of Bern) describing each ballot measure: its type, its policy area, and what the parties recommended.
- **Yes-share:** of the people who voted yes or no, the percentage who voted yes. Blank and invalid ballots are left out.
- **Deviation:** the municipality's yes-share minus the national yes-share. It is measured in percentage points. +5 means the municipality voted 5 points more "yes" than Switzerland as a whole.
- **Swiss voters abroad:** Swiss citizens living abroad who vote. The national figures include them, but they are not a municipality, so they have no row in `municipal_results.csv`.

## How the two files link

The two files are joined on **`vote_id`**. All 146 values of `vote_id` appear in both files.

- One row in `votes.csv` matches about 2,100 rows in `municipal_results.csv`, one for each municipality.
- Each row in `municipal_results.csv` matches exactly one row in `votes.csv`.
- `vote_date`, `national_yes_pct`, `measure_type`, `policy_area` and the six `rec_` columns appear in both files, and they agree, so the municipal file can be used on its own.
- `vote_id` must be read as a number when joining. The same measure is written `644.0000` in `municipal_results.csv` and `644.0` in `votes.csv`, so a join on the raw text would find no matches.
- Only `votes.csv` has `fso_vote_id`, `provisional`, `title_de`, `policy_area_code` and the national vote counts.

---

## 1. `data/processed/municipal_results.csv`

**One row is** one municipality's result on one ballot measure.

This is the clean dataset with all votes, for looking up results. The models do not use it: they use `model_table.csv` (section 4.3).

**Number of rows:** 307,168, with 21 columns. It covers 146 ballot measures on 52 voting days, from 07.03.2010 to 27.09.2026, and 2,105 municipalities.

**Why not 146 × 2,105 = 307,330 rows?** Two very small municipalities in the canton of Bern are not listed for every measure: Jaberg only from 04.03.2018 and Rüti bei Lyssach only from 07.03.2021. That accounts for the 162 rows that are absent. Depending on the measure, there are 2,103, 2,104 or 2,105 municipalities (70, 22 and 54 measures, respectively).

**Things to know when reading it**

- **Municipal boundaries are those of 1 January 2026, for every vote.** The FSO has already added together municipalities that merged later. A 2012 result for a municipality formed in 2022 is the sum of its former parts.
- **Moutier appears in the canton of Jura throughout**, although it only moved there from Bern on 1 January 2026.
- **Results that the FSO still marks as provisional (the 10 measures of 2026) are included.** This file has no column saying so: use `provisional` in `votes.csv`.
- **Very small municipalities can have extreme values.** The smallest row has only 6 yes and no votes, and `deviation` ranges from -69.4 to 62.2.
- **The national yes-share includes Swiss voters abroad**, so adding up this file's yes votes gives slightly less than the national total.

### Columns

| Column | What it means | Unit | How it was calculated | Example | Missing |
|---|---|---|---|---|---|
| `vote_date` | The day the vote took place. | Date (YYYY-MM-DD) | Not computed. From the FSO file for that voting day. | 2021-06-13 | 0 |
| `vote_id` | The Swissvotes number of the ballot measure. It identifies the question voted on, and links this file to `votes.csv`. | Identifier | FSO measure number ÷ 10 (FSO 6440 becomes 644.0; FSO 5521 becomes 552.1). | 644.0000 | 0 |
| `canton_id` | Number of the canton (1 to 26). | Identifier | Not computed. From the FSO file. | 22 | 0 |
| `canton_name` | Name of the canton. | Text | Not computed. From the FSO file. | Vaud | 0 |
| `municipality_id` | Official FSO number of the municipality. It is the municipality's identifier across all votes. | Identifier | Not computed. From the FSO file. | 5586 | 0 |
| `municipality_name` | Name of the municipality in 2026. | Text | Not computed. From the FSO file. | Lausanne | 0 |
| `yes_votes` | How many people in the municipality voted yes. | Votes | Not computed. From the FSO file. | 21961 | 0 |
| `no_votes` | How many people in the municipality voted no. | Votes | Not computed. From the FSO file. | 10469 | 0 |
| `yes_no_votes` | Total of yes and no votes. Blank and invalid ballots are not included. | Votes | `yes_votes + no_votes` | 32430 | 0 |
| `eligible_voters` | How many people in the municipality were entitled to vote. | People | Not computed. From the FSO file. | 66236 | 0 |
| `yes_pct` | The municipality's yes-share: of those who voted yes or no, the percentage who voted yes. | % (0 to 100) | `100 × yes_votes / yes_no_votes`, rounded to 4 decimals. | 67.7182 | 0 |
| `national_yes_pct` | The yes-share of Switzerland as a whole on this measure, including Swiss voters abroad. | % (0 to 100) | `100 × national_yes_votes / national_yes_no_votes` (see `votes.csv`), rounded to 4 decimals. It reproduces the FSO's published figure. | 48.4074 | 0 |
| `deviation` | **The project's target variable.** How far the municipality's yes-share is above (positive) or below (negative) the national yes-share. | Percentage points | `yes_pct − national_yes_pct`, computed before rounding, then rounded to 4 decimals. Subtracting the rounded columns can differ by up to 0.0001. | 19.3108 | 0 |
| `measure_type` | The legal type of the ballot measure. | Category | Swissvotes `rechtsform`, code replaced by its name. | Optional referendum | 0 |
| `policy_area` | The main policy area of the measure. | Category | Swissvotes `d1e1` (first listed domain, top level), code replaced by its English name. | Environment and living space | 0 |
| `rec_fdp` | What the FDP (The Liberals) recommended. | Category | Swissvotes `p-fdp`, code replaced by its name. | yes | 0 |
| `rec_sp` | What the SP (Social Democrats) recommended. | Category | Swissvotes `p-sps`, code replaced by its name. | yes | 0 |
| `rec_svp` | What the SVP (Swiss People's Party) recommended. | Category | Swissvotes `p-svp`, code replaced by its name. | no | 0 |
| `rec_centre` | What the Centre recommended: the CVP for votes before it became Die Mitte on 1.1.2021, Die Mitte afterwards. | Category | Swissvotes `p-cvp` or `p-mitte`, whichever party existed on that date, code replaced by its name. | yes | 0 |
| `rec_greens` | What the Green Party recommended. | Category | Swissvotes `p-gps`, code replaced by its name. | yes | 2,103 |
| `rec_glp` | What the Green Liberals recommended. | Category | Swissvotes `p-glp`, code replaced by its name. | yes | 0 |

The examples come from the first row shown below (Lausanne, CO2 Act). The only missing values are in `rec_greens`: 2,103 rows, which are all the municipalities on a single measure (see the note on missing recommendations in section 3).

### Three example rows

The rows are shown vertically, because the table has 21 columns. All three are for the same ballot measure.

| Column | Row 1: Lausanne | Row 2: Zürich | Row 3: Muotathal |
|---|---|---|---|
| `vote_date` | 2021-06-13 | 2021-06-13 | 2021-06-13 |
| `vote_id` | 644.0000 | 644.0000 | 644.0000 |
| `canton_id` | 22 | 1 | 5 |
| `canton_name` | Vaud | Zürich | Schwyz |
| `municipality_id` | 5586 | 261 | 1367 |
| `municipality_name` | Lausanne | Zürich | Muotathal |
| `yes_votes` | 21961 | 100558 | 362 |
| `no_votes` | 10469 | 38492 | 1751 |
| `yes_no_votes` | 32430 | 139050 | 2113 |
| `eligible_voters` | 66236 | 234017 | 2668 |
| `yes_pct` | 67.7182 | 72.3179 | 17.1320 |
| `national_yes_pct` | 48.4074 | 48.4074 | 48.4074 |
| `deviation` | 19.3108 | 23.9105 | -31.2753 |
| `measure_type` | Optional referendum | Optional referendum | Optional referendum |
| `policy_area` | Environment and living space | Environment and living space | Environment and living space |
| `rec_fdp` | yes | yes | yes |
| `rec_sp` | yes | yes | yes |
| `rec_svp` | no | no | no |
| `rec_centre` | yes | yes | yes |
| `rec_greens` | yes | yes | yes |
| `rec_glp` | yes | yes | yes |

**Row 1 in a sentence.** In this row, Lausanne (canton of Vaud) voted 67.7% yes on the CO2 Act (*CO2-Gesetz*, vote 644) on 13 June 2021, which is 19.3 percentage points above the national yes-share of 48.4%. Of the 66,236 people entitled to vote there, 21,961 voted yes and 10,469 voted no.

---

## 2. `data/processed/votes.csv`

**One row is** one federal ballot measure, with its national result and its description from Swissvotes.

**Number of rows:** 146, with 19 columns. 92 measures are from votes up to 2020: 83 are the training votes (2012 to 2020), 8 are only used as history (2010 and 2011) and 1 is a tie-break question. 54 are from 2021 to 2026: 53 test votes and 1 tie-break question. 10 measures, all from 2026, are still provisional.

**Things to know when reading it**

- One voting day usually has several rows, one per measure.
- `title_de` is not an identifier: two different measures are both called "Asylgesetz" (votes 571 in 2013 and 604 in 2016). Use `vote_id` instead.
- `vote_id` has decimals only on the two counter-proposal days: 552.1 to 552.3 (28.11.2010) and 682.1 to 682.3 (08.03.2026).

### Columns

| Column | What it means | Unit | How it was calculated | Example | Missing |
|---|---|---|---|---|---|
| `vote_date` | The day the vote took place. | Date (YYYY-MM-DD) | Not computed. From the FSO file for that voting day. | 2021-06-13 | 0 |
| `vote_id` | The Swissvotes number of the ballot measure. It links this file to `municipal_results.csv`. | Identifier | `fso_vote_id` ÷ 10. | 644.0 | 0 |
| `fso_vote_id` | The FSO's number for the same ballot measure. | Identifier | Not computed. From the FSO file. | 6440 | 0 |
| `provisional` | `True` if the FSO still marks the result as provisional, meaning counted but not yet officially validated. This applies to the 10 measures of 2026. | True / False | Not computed. From the FSO file (`provisorisch`). | False | 0 |
| `title_de` | Short title of the measure, in German. | Text | Swissvotes `titel_kurz_d`. | CO2-Gesetz | 0 |
| `measure_type` | The legal type of the ballot measure. | Category | Swissvotes `rechtsform`, code replaced by its name. | Optional referendum | 0 |
| `policy_area_code` | The Swissvotes number of the main policy area (1 to 12). | Code | Swissvotes `d1e1`. | 9 | 0 |
| `policy_area` | The main policy area, in words. | Category | `policy_area_code` replaced by its English name. | Environment and living space | 0 |
| `rec_fdp` | What the FDP (The Liberals) recommended. | Category | Swissvotes `p-fdp`, code replaced by its name. | yes | 0 |
| `rec_sp` | What the SP (Social Democrats) recommended. | Category | Swissvotes `p-sps`, code replaced by its name. | yes | 0 |
| `rec_svp` | What the SVP (Swiss People's Party) recommended. | Category | Swissvotes `p-svp`, code replaced by its name. | no | 0 |
| `rec_centre` | What the Centre recommended: the CVP before 1.1.2021, Die Mitte afterwards. | Category | Swissvotes `p-cvp` or `p-mitte`, whichever party existed on that date, code replaced by its name. | yes | 0 |
| `rec_greens` | What the Green Party recommended. | Category | Swissvotes `p-gps`, code replaced by its name. | yes | 1 |
| `rec_glp` | What the Green Liberals recommended. | Category | Swissvotes `p-glp`, code replaced by its name. | yes | 0 |
| `national_yes_votes` | Yes votes in the whole country, including Swiss voters abroad. | Votes | Not computed. From the FSO file. | 1568032 | 0 |
| `national_no_votes` | No votes in the whole country, including Swiss voters abroad. | Votes | Not computed. From the FSO file. | 1671210 | 0 |
| `national_yes_no_votes` | Total of national yes and no votes. | Votes | `national_yes_votes + national_no_votes` | 3239242 | 0 |
| `national_valid_votes` | Valid ballots in the whole country. It equals `national_yes_no_votes`, except on the two counter-proposal days (6 measures), where a voter could leave one of the three questions empty. | Ballots | Not computed. From the FSO file. | 3239242 | 0 |
| `national_yes_pct` | The national yes-share, including Swiss voters abroad. | % (0 to 100) | `100 × national_yes_votes / national_yes_no_votes`. It reproduces the FSO's published figure. | 48.4073743178188 | 0 |

The examples come from the first row shown below (CO2 Act). The only missing value is in `rec_greens`, on one measure (see section 3).

### Three example rows

The three rows show an ordinary measure, a tie-break question and a provisional measure.

| Column | Row 1: CO2 Act | Row 2: tie-break question, 2010 | Row 3: counter-proposal, 2026 (provisional) |
|---|---|---|---|
| `vote_date` | 2021-06-13 | 2010-11-28 | 2026-03-08 |
| `vote_id` | 644.0 | 552.3 | 682.2 |
| `fso_vote_id` | 6440 | 5523 | 6822 |
| `provisional` | False | False | True |
| `title_de` | CO2-Gesetz | Stichfrage zu Ausschaffungsinitiative und Gegenentwurf | Bundesbeschluss über Währung und Bargeldversorgung |
| `measure_type` | Optional referendum | Tie-break question | Direct counter-proposal |
| `policy_area_code` | 9 | 10 | 4 |
| `policy_area` | Environment and living space | Social policy | Economy |
| `rec_fdp` | yes | prefer counter-proposal | yes |
| `rec_sp` | yes | prefer counter-proposal | yes |
| `rec_svp` | no | prefer initiative | yes |
| `rec_centre` | yes | prefer counter-proposal | yes |
| `rec_greens` | yes | (empty) | yes |
| `rec_glp` | yes | prefer counter-proposal | no |
| `national_yes_votes` | 1568032 | 1252761 | 2169303 |
| `national_no_votes` | 1671210 | 1271365 | 785762 |
| `national_yes_no_votes` | 3239242 | 2524126 | 2955065 |
| `national_valid_votes` | 3239242 | 2674627 | 3081025 |
| `national_yes_pct` | 48.4073743178188 | 49.63147640014801 | 73.40965427156425 |

**Row 1 in a sentence.** In this row, the Swiss voted on the CO2 Act (*CO2-Gesetz*, vote 644), an optional referendum in the area "Environment and living space", on 13 June 2021. Nationally, 1,568,032 voted yes and 1,671,210 voted no, a yes-share of 48.4%, so the measure did not reach a majority of the votes. The FDP, SP, Centre, Greens and Green Liberals recommended yes, and the SVP recommended no.

---

## 3. Category values

**`measure_type`** (number of measures in brackets):

| Value | Meaning |
|---|---|
| Mandatory referendum (10) | A constitutional change proposed by Parliament, which must go to a vote. |
| Optional referendum (53) | A law passed by Parliament, put to a vote because opponents collected enough signatures. |
| Popular initiative (73) | A constitutional change proposed by citizens who collected signatures. |
| Direct counter-proposal (8) | Parliament's alternative to a popular initiative. |
| Tie-break question (2) | If both an initiative and its counter-proposal were accepted, which of the two should apply. |

**`policy_area`** (`policy_area_code` and number of measures in brackets): State organisation (1; 11), Foreign policy (2; 6), Security policy (3; 9), Economy (4; 13), Agriculture (5; 8), Public finances (6; 15), Energy (7; 3), Transport and infrastructure (8; 8), Environment and living space (9; 19), Social policy (10; 44), Education and research (11; 4), Culture, religion, media (12; 6).

**`rec_` columns (party recommendations):**

| Value | Meaning |
|---|---|
| yes | The party recommended voting yes. |
| no | The party recommended voting no. |
| free vote | The party left the choice to its voters. |
| prefer counter-proposal | On a tie-break question, the party preferred the counter-proposal. |
| prefer initiative | On a tie-break question, the party preferred the initiative. |
| (empty) | The recommendation is unknown. |

The cleaning script also has labels for "none" and "blank ballot", but neither value occurs in these data.

**The one missing recommendation:** Swissvotes records the Greens' position on the tie-break question of 28.11.2010 (vote 552.3) as unknown. That gives 1 empty value in `votes.csv` and 2,103 in `municipal_results.csv`.

**Tie-break questions:** the FSO still reports "yes" and "no" counts for these. The data indicate that "yes" stands for preferring the initiative: across municipalities, the yes-share on the tie-break question correlates at 0.98 (2010) and 0.92 (2026) with the yes-share on the initiative itself. This is inferred from the data, and I did not find it stated in the FSO documentation.

---

## 4. Other tables built by the cleaning script

All four are built by `code/02_clean.py` (sections 4 to 7).

### 4.1 `data/processed/municipal_profile.csv`

**One row is** one municipality, in the municipal structure of 1 January 2026 (2,105 rows, the same municipalities as in `municipal_results.csv`). All values describe the municipality in **2019** (regional portraits 2021 edition, FSO), so they are known before every vote in the test period.

**How it was built**

- The regional portraits use the structure of 1 January 2021 (2,172 municipalities). Each of them was followed through the FSO list of municipality changes to the 2026 municipality that contains it. 35 municipalities of 2026 are combinations of 97 municipalities of 2021.
- When municipalities were combined, every share is an average of the parts **weighted by their 2019 population**. For `urban_rural` and `language_region`, the value of the part with the most residents is used (the parts differ for `urban_rural` in 12 cases, for `language_region` in none).
- 5 tiny municipalities of Bern (Meienried, Hellsau, Deisswil bei Münchenbuchsee, Oberhünigen, Niedermuhlern; 1,166 residents) are left out: they never have their own row in the vote results, because their votes are counted with another municipality.
- **Missing party shares.** If a party had no list in a canton in 2019, the FSO leaves its share empty for the whole canton ("not applicable"); it is set to 0 here (801 values). The six cantons with a single National Council seat are flagged (`single_seat_canton`), because there the "party shares" are the result of one race between candidates. 6 tiny Bern municipalities had no party data at all and got the canton median (5 of them are then left out, see above; the sixth is Rüti bei Lyssach, which is excluded from modelling anyway).
- The FSO notes that the 2019 values for Verzasca, Lavertezzo and Cugnasco-Gerra (Ticino) are only approximate, because of territory changes in October 2020.

| Column | What it means | Unit | Source |
|---|---|---|---|
| `municipality_id`, `municipality_name`, `canton_id`, `canton_name` | As in `municipal_results.csv` (2026). | | FSO vote results |
| `population_2019` | Residents at the end of 2019. Used as the weight when combining municipalities. | People | Portraits `Ind_01_01` |
| `share_age_0_19` | Share of residents aged 0 to 19. | % | `Ind_01_04` |
| `share_age_65_plus` | Share of residents aged 65 or over. (The share aged 20 to 64 is left out: the three shares sum to 100.) | % | `Ind_01_06` |
| `share_foreign` | Share of residents without Swiss citizenship. | % | `Ind_01_08` |
| `party_fdp`, `party_sp`, `party_svp`, `party_glp`, `party_greens` | Party's share of the vote, National Council election 2019. | % | `Ind_14_01`, `_03`, `_04`, `_06`, `_09` |
| `party_centre` | CVP + BDP, which merged into Die Mitte in 2021. Matches `rec_centre`. | % | `Ind_14_02` + `Ind_14_07` |
| `urban_rural` | urban / intermediate / rural (FSO urban-rural typology 2012). | Category | Spatial classifications `STALAN2012` |
| `language_region` | German / French / Italian / Romansh. **Each municipality gets one language region**, even where two languages are spoken (e.g. Biel/Bienne, Fribourg); this is the FSO's own assignment. | Category | `SPRGEB2016` |
| `n_parts_2021` | Number of 2021 municipalities combined into this one (1 = no merger). | Count | |
| `single_seat_canton` | 1 if the canton elected a single National Council seat in 2019 (UR, OW, NW, GL, AR, AI; 65 municipalities). These municipalities are excluded from modelling (see `exclude_from_model` in 4.3). | 0/1 | |

### 4.2 `data/processed/national_party_shares_2019.csv`

Six rows: national share of FDP 15.1, Centre (CVP + BDP) 13.8, SP 16.8, SVP 25.6, GLP 7.8, Greens 13.2 (%), from the "CH" row of the regional portraits. Used to see where a party is stronger than in Switzerland as a whole.

### 4.3 `data/processed/model_table.csv`

**One row is** one municipality's result on one ballot measure, ready for modelling: 302,960 rows, 144 measures, 2,105 municipalities, no missing values.

- It is `municipal_results.csv` **without the 2 tie-break questions** (552.3 of 28.11.2010 and 682.3 of 08.03.2026; 4,208 rows), because they are not yes/no questions.
- The `rec_` columns are numbers here: **yes = +1, no = −1, anything else = 0** (after removing the tie-breaks, the only other value is "free vote": SP 3, SVP 3, Centre 2, Greens 7, GLP 4 measures).
- All columns of `municipal_profile.csv` are added, except the names.
- `exclude_from_model` = 1 marks rows that are kept in the file but must be left out of model fitting and evaluation (9,488 rows, 3.13% of rows, 3.05% of yes + no votes):
  - Rüti bei Lyssach (422) and Jaberg (868), 128 rows: they have their own results only from 2021 and 2018, so their history is incomplete.
  - The 65 municipalities of the six single-seat cantons (UR, OW, NW, GL, AR, AI), 9,360 rows, 3.04% of yes + no votes. With one seat elected by majority vote, their 2019 "party shares" show which candidates ran, not how much support each party has (in Glarus, for example, SVP and FDP had no candidate, so their share is 0, while the Centre gets about 62% from the BDP seat). Used in the party × recommendation interactions, these values would be misleading.
- Names (`canton_name`, `municipality_name`) are left out to keep the file small; they are in `municipal_profile.csv`.

### 4.4 `data/processed/cantonal_recommendations.csv`

Used only for the extra variant 3c in `03b_additional.ipynb`. **One row is** a cantonal party section that recommended something different from its national party
on one ballot measure (935 rows, 121 of the 144 analysed measures). Source: Swissvotes columns `pdev-<party>_<canton>` (codebook: "Abweichende Parole der
Kantonalsektion"); an empty Swissvotes cell means "same as the national party, or unknown", so some deviations may be missing.

| Column | What it means |
|---|---|
| `vote_id` | Swissvotes number of the measure. |
| `section` | Canton abbreviation (ZH ... JU); for Valais also `VSo` (Oberwallis, German-speaking section) and `VSr` (Valais romand, French-speaking section). |
| `party` | fdp, sp, svp, centre (CVP sections until 2020, Mitte sections from 2021), greens, glp. |
| `cantonal_recommendation` | +1 yes, −1 no, 0 no recommendation / blank ballot / free vote (Swissvotes codes 1, 2, 3–5). |

---

## 5. Outputs of `code/03_model.ipynb` and `code/03b_additional.ipynb`

Models 0 to 4 and 1c are in `03_model.ipynb`, all other versions in `03b_additional.ipynb`. The second notebook adds its rows or columns to `model_comparison.csv`, `per_vote_errors.csv`, `bootstrap.csv` and `robustness.csv`.

All errors are in percentage points of the gap (municipal yes-share − national yes-share). "Weighted" = each municipality counts by its yes + no votes.
Training votes: 2012–2020 (83); test votes: 2021–2026 (53). Rows marked `exclude_from_model` are left out everywhere.

**Model labels** (used in the tables below):

| Label | What it predicts the gap with |
|---|---|
| 0 Gap = 0 | nothing: each municipality votes like Switzerland (reference) |
| 1 Benchmark | the municipality's average gap in all earlier votes |
| 1b | average gap in earlier votes where the SVP gave the same recommendation (usual benchmark if fewer than 3) |
| 1c | average gap in the 10 earlier votes with the most similar six-party recommendations |
| 1c-frozen | as 1c, but test votes may only use votes up to 2020 |
| 2 Linear regression | benchmark + municipal profile, weighted least squares |
| 3 Ridge + interactions | 2 + ballot-measure features and the pre-specified interactions (main model) |
| 3a / 3b | ridge with only the party × recommendation interactions / only the topic features |
| 3c | as 3a, with cantonal party sections' recommendations where they differ |
| 3r / 3ar | 3 / 3a re-centred per vote (mean predicted gap weighted by eligible voters set to 0) |
| 3-updated | model 3 refitted before each test year on all earlier votes |
| 4 Neural network | MLPRegressor on the features of model 3 |

| File | One row is | Columns |
|---|---|---|
| `predictions.csv` | a (vote, municipality) of the training or test period | identifiers, `period`, `yes_no_votes`, `policy_area`, `language_region`, `urban_rural`, `national_yes_pct`, `yes_pct`, `deviation` (actual gap), predicted gaps `model0`, `benchmark`, `model2`, `model3`, `model4`, and the matching predicted yes-shares `*_yes_pct` (= national yes-share + predicted gap). The figures only use `benchmark` and `model3`; the other predictions are there for looking up |
| `predictions_knn.csv` | a (vote, municipality) of the training or test period | `vote_id`, `municipality_id`, `benchmark_knn` (prediction of 1c); in its own file, because 1c was added later |
| `predictions_exact.csv` | a (vote, municipality) of the training or test period | `vote_id`, `municipality_id`, and the predictions `benchmark`, `benchmark_knn`, `model3` without rounding, read by `03b_additional.ipynb` |
| `model_comparison.csv` | a model (labels above) | weighted and unweighted MAE on training and test votes; `test R2 weighted`: 1 minus the weighted squared error divided by the weighted variance of the gap, over all test rows together; on how many of the 53 test votes the model's per-vote weighted MAE is lower than the benchmark's and than ridge's; `origin`: planned in the proposal, or added during the analysis (the proposal planned the neural network only if clear patterns remained in the errors) |
| `per_vote_errors.csv` | a test vote | date, policy area, national yes-share, and the weighted MAE of every model on that vote (columns named as in `predictions.csv`; `benchmark_svp` = 1b, `benchmark_knn` = 1c, `benchmark_knn_frozen` = 1c-frozen, `model3_updated`, `model3_centred` = 3r, `model3a_centred` = 3ar). The figures only use `benchmark`, `model3` and `benchmark_knn`; the other models are there for looking up |
| `robustness_bootstrap.csv` | a version of 1c compared with ridge, cut-off at 2020 | weighted test MAE of 1c minus ridge with 95% bootstrap interval (62 test votes): 1c as it is, 1c with votes up to 2019 only, 1c with k = 20 |
| `robustness_k.csv` | a value of k for benchmark 1c (5, 10, 20) | test MAE, weighted and unweighted, with the cut-off at 2021 and at 2020; k = 10 was chosen on the validation votes 2016–2020, not with this table |
| `robustness.csv` | a model (0–4 and 1c) | test MAE with the train/test cut-off at 2021 (main) and at 2020, and per-vote comparisons for the 2020 cut-off |
| `model_settings.json` | (settings, not a table) | the values chosen in `03_model.ipynb` on the validation years: `k` of benchmark 1c, `alpha` of ridge, and `network` (neurons per hidden layer); read by `03b_additional.ipynb` and `04_figures.ipynb` |
| `ridge_coefficients.csv` | a feature of model 3 | coefficient on the standardised scale and per unit of the feature |
| `bootstrap.csv` | a difference between two models | weighted test MAE of the first minus the second, and the 95% interval from 2,000 bootstrap draws of the 53 test votes |

---

## 6. Boundaries for the map

`data/raw/fso_boundaries/` has two FSO files with simplified boundaries on 1 January 2025: municipalities (`Communes_K4_20250101_2056.geojson`, column `GDENR` = `municipality_id`) and lakes (`Lacs_K4_20250101_2056.geojson`). `code/04_figures.ipynb` applies the mergers until 1 January 2026. The map then has 2,110 municipalities and the other tables 2,105, because five municipalities in Bern have no own vote results (they are counted with a neighbour).
