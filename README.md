# Predicting the map before the vote: Swiss municipalities in federal votes

This project predicts, before any results are known, how far each Swiss municipality's yes-share will be from the national yes-share in a federal vote (144 votes, 2010–2026, about 2,100 municipalities). It compares a benchmark (the municipality's average gap in earlier votes) with weighted and ridge regressions and a small neural network, and tests whether the characteristics of the ballot measure (party recommendations, policy area) improve the prediction.

## Recording

Presentation of the project (about 15 minutes): https://youtu.be/0WJDjtq_ULg

## Install

Written for Python 3.12 (the Nuvolos workspace).

The results were produced with Python 3.14.10, pandas 3.1.1, numpy 2.5.4, scikit-learn 1.9.1, matplotlib 3.11.2, geopandas 1.2.1 (also requests 2.34.2, jupyter 1.1.1). `requirements.txt` pins these versions, except jupyter, which does not affect the results. The pipeline was also tested on Python 3.12 with pandas 2.2.3, with the same results.

```
pip install -r requirements.txt
```

## Run, in order (from the repository root)

To run everything, from the repository root:

```
python main.py
```

It takes about 10 minutes and runs the five steps below in order. Each step can also be run on its own:

| Step | Command | Time | Produces |
|---|---|---|---|
| 1 | `python code/01_get_data.py` | about 25 s (full download of `data/raw/`); a few seconds if the files are present | `data/raw/`: vote results, Swissvotes, regional portraits, municipality changes, spatial classifications, municipal boundaries |
| 2 | `python code/02_clean.py` | about 20 s | `data/processed/`: `votes.csv`, `municipal_results.csv`, `municipal_profile.csv`, `national_party_shares_2019.csv`, `model_table.csv`, `cantonal_recommendations.csv` |
| 3 | `jupyter nbconvert --to notebook --execute --inplace code/03_model.ipynb` (or run all cells in Jupyter) | 5 to 8 min | models 0 to 4 and benchmark 1c, assumption checks, robustness check, bootstrap; `data/processed/`: `predictions.csv`, `predictions_knn.csv`, `predictions_exact.csv`, `model_comparison.csv`, `per_vote_errors.csv`, `robustness.csv`, `ridge_coefficients.csv`, `bootstrap.csv`, `model_settings.json` |
| 4 | `jupyter nbconvert --to notebook --execute --inplace code/03b_additional.ipynb` | 1 to 2 min | additional versions (1b, 1c-frozen, 3a, 3b, 3c, 3-updated, 3r, 3ar); adds its rows to `model_comparison.csv`, `per_vote_errors.csv`, `bootstrap.csv` and `robustness.csv`; `robustness_k.csv` (benchmark 1c with other values of k), `robustness_bootstrap.csv` (1c against ridge with the earlier cut-off) |
| 5 | `jupyter nbconvert --to notebook --execute --inplace code/04_figures.ipynb` | about 20 s | `figures/`: every figure and table listed below |

After running step 3 again, also run step 4, because step 3 writes these four tables without the additional versions.

Each step reads only what the previous steps saved, so a step can be rerun on its own. Times measured on a laptop. Random seeds are fixed, so the results are the same on every run.

**The data is committed** (`data/raw/` and `data/processed/`), so steps 2 to 5 can be run without downloading anything. `01_get_data.py` skips every file that already exists; delete a file to download it again (for the vote results, delete the whole folder `data/raw/fso_votes/`). The data is frozen: the 2026 vote results were downloaded on 7 November 2026. Nine votes of 2026 were still marked provisional by the FSO at that date (counted, not yet validated); re-downloaded on 30 November 2026, the files were identical.

**Updating with new votes**

1. In `code/01_get_data.py`, change `LAST_VOTE_DATE` and `N_VOTING_DAYS`.
2. Delete the folder `data/raw/fso_votes/` and the file `data/raw/swissvotes/swissvotes_dataset.csv`, so that both are downloaded again.
3. Run all steps again. The results will then change, and texts with fixed numbers (for example "53 test votes") have to be adapted.

For votes from 2027, the list of municipality changes (end date in `01_get_data.py`) and the years of 3-updated in `03b_additional.ipynb` also have to be extended.

`docs/data_dictionary.md` describes every processed table and column; `docs/proposal.md` is the approved project proposal.

## Figures and tables (`figures/`, made by `code/04_figures.ipynb`)

| File | Shows |
|---|---|
| `fig_a_deviation_four_municipalities.png` | the gap of Lausanne, Zürich, Lugano and Muotathal in every vote (motivation) |
| `fig_b_test_mae_by_model.png` | test error of models 0–4 and benchmark 1c, weighted and unweighted |
| `fig_c_per_vote_benchmark_vs_ridge.png` | per test vote: benchmark error vs ridge error, coloured by how lopsided the vote was |
| `fig_d_party_effects.png` | ridge's party × recommendation effects, per 10 points and per standard deviation of local party strength |
| `fig_e_error_by_language_and_area.png` | test error of benchmark, ridge and 1c by language region and policy area |
| `fig_f_ridge_error_over_time.png` | ridge's per-vote test error over 2021–2026 |
| `fig_g_spread_ratio_by_lopsidedness.png` | spread of ridge's predicted gaps relative to the actual gaps, per test vote |
| `fig_h_map_error_1c.png` | map: plain average test error of 1c in each municipality, not weighted by voters |
| `table_data_summary.csv` | summary of the data: the gap in each period, and the profile of the 2,038 modelled municipalities (unweighted) |
| `table_model_comparison.csv` | main models (0, 1, 1b, 1c, 2, 3, 3a, 3b, 4): weighted and unweighted MAE, weighted R² on the test votes, test votes beating the benchmark and ridge, and whether the model was planned in the proposal or added during the analysis |
| `table_model_variants.csv` | the same for the variants of 1c and ridge (1c-frozen, 3c, 3-updated, 3r, 3ar) |
| `table_robustness.csv` | models 0–4 and 1c with the train/test cut-off one year earlier |
| `table_robustness_k.csv` | benchmark 1c with k = 5, 10 and 20 |
| `table_robustness_bootstrap.csv` | 1c minus ridge with the earlier cut-off, with 95% bootstrap intervals |
| `table_bootstrap.csv` | 95% bootstrap intervals for differences in test error between models |
| `table_error_by_canton.csv` | test error of benchmark and ridge by canton |
| `table_calibration.csv` | calibration slope (actual gap on predicted gap, test votes) of benchmark, ridge and 1c |
| `table_error_by_language.csv` | test error of benchmark, ridge and 1c by language region (the numbers of figure e) |
| `table_error_by_vote_type.csv` | test error of benchmark, ridge and 1c on left–right vs cross-cutting votes, and how similar the 10 earlier votes used by 1c are |
| `table_spread_per_vote.csv` | per test vote: spread of predicted and actual gaps |

## Data sources

Terms as listed in the [opendata.swiss catalogue](https://opendata.swiss/en/terms-of-use) on 30 November 2026 (the category of each file is in brackets).

| Data | Source | Terms of use |
|---|---|---|
| Federal vote results by municipality, 2010–2026 | Federal Statistical Office (FSO), [Real-time data on federal popular votes](https://opendata.swiss/de/dataset/echtzeitdaten-am-abstimmungstag-zu-eidgenoessischen-abstimmungsvorlagen); [codebook](https://bfspoku.github.io/wd-poku/codebook_popvotes.html) | "Open use. Use for commercial purposes requires permission of the data owner." (`terms_ask`): free non-commercial use; citing the source is recommended. |
| Municipal profile 2019: population, age, foreign residents, party shares in the 2019 National Council election | FSO, [Regional portraits 2021: key data of all communes](https://opendata.swiss/de/dataset/regionalportrats-2021-kennzahlen-aller-gemeinden) | "Open use. Must provide the source." (`terms_by`): the source (author, title, link) must be cited. |
| Municipality changes (mergers) 2010–2026 | FSO, [Historicised list of municipalities of Switzerland](https://opendata.swiss/de/dataset/historisiertes-gemeindeverzeichnis-der-schweiz) ("Mutationen der Gemeinden") | "Open use." (`terms_open`): citing the source is recommended. |
| Language region and urban/rural type (1 January 2021) | FSO, same dataset ("Raumgliederungen der Gemeinden"), file for 1 January 2021 | "Open use." (`terms_open`): citing the source is recommended. |
| Municipal boundaries and lakes for the map (1 January 2025, mergers until 2026 applied in `04_figures.ipynb`) | FSO, [Generalised municipal boundaries: geodata](https://opendata.swiss/de/dataset/generalisierte-gemeindegrenzen-geodaten2) | "Open use. Must provide the source." (`terms_by`): the source (author, title, link) must be cited. |
| Policy area, type of measure, party recommendations | [Swissvotes dataset](https://swissvotes.ch/page/dataset) (Année Politique Suisse, University of Bern) | Creative Commons Attribution 4.0 International (CC BY 4.0): free use, attribution required. |
