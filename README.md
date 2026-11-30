# Predicting the map before the vote: Swiss municipalities in federal votes

This project predicts, before any results are known, how far each Swiss municipality's yes-share will be from the national yes-share in a federal vote (144 votes, 2010–2026, about 2,100 municipalities). It compares a benchmark (the municipality's average gap in earlier votes) with weighted and ridge regressions and a small neural network, and tests whether the characteristics of the ballot measure (party recommendations, policy area) improve the prediction.

## Install

Written for Python 3.12 (the Nuvolos workspace).

```
pip install -r requirements.txt
```

## Run, in order (from the repository root)

| Step | Command | Time | Produces |
|---|---|---|---|
| 1 | `python code/01_get_data.py` | under 1 min (data already present); a few minutes for a full download | `data/raw/`: vote results, Swissvotes, regional portraits, municipality changes, spatial classifications |
| 2 | `python code/02_clean.py` | about 40 s | `data/processed/`: `votes.csv`, `municipal_results.csv`, `municipal_profile.csv`, `national_party_shares_2019.csv`, `model_table.csv` |
| 3 | `jupyter nbconvert --to notebook --execute --inplace code/03_model.ipynb` (or run all cells in Jupyter) | about 6 min | models 0–4, checks and robustness check; `data/processed/`: `predictions.csv`, `model_comparison.csv`, `per_vote_errors.csv`, `robustness.csv`, `ridge_coefficients.csv` |
| 4 | `jupyter nbconvert --to notebook --execute --inplace code/04_figures.ipynb` (or run all cells in Jupyter) | under 1 min | `figures/`: figures a–e (`fig_*.png`) and tables (`table_*.csv`) used in the paper |

Each step reads only what the previous steps saved, so any step can be rerun on its own. Times measured on a laptop. Random seeds are fixed, so the results are the same on every run.

**The data is committed** (`data/raw/` and `data/processed/`), so steps 2–4 can be run without downloading anything. `01_get_data.py` skips every file that already exists; delete a file to download it again. The data is frozen: the 2026 vote results were downloaded on 7 November 2026. Nine votes of 2026 were still marked provisional by the FSO at that date (counted, not yet validated); re-downloaded on 30 November 2026, the files were identical.

`docs/data_dictionary.md` describes every processed table and column; `docs/proposal.md` is the approved project proposal.

## Data sources

| Data | Source | Licence / terms |
|---|---|---|
| Federal vote results by municipality, 2010–2026 | Federal Statistical Office (FSO), via opendata.swiss: [Echtzeitdaten am Abstimmungstag zu eidgenössischen Abstimmungsvorlagen](https://opendata.swiss/de/dataset/echtzeitdaten-am-abstimmungstag-zu-eidgenoessischen-abstimmungsvorlagen); [codebook](https://bfspoku.github.io/wd-poku/codebook_popvotes.html) | opendata.swiss terms "Open use. Must provide the source." |
| Policy area, type of measure, party recommendations | [Swissvotes dataset](https://swissvotes.ch/page/dataset) (Année Politique Suisse, University of Bern) | CC BY 4.0 |
| Municipal profile 2019: population, age, foreign residents, party shares in the 2019 National Council election | FSO, [Regional portraits 2021: key figures of all municipalities](https://opendata.swiss/de/dataset/regionalportrats-2021-kennzahlen-aller-gemeinden) | opendata.swiss terms "Open use. Must provide the source." |
| Language region and urban/rural type (1 January 2021) | FSO, [spatial classifications of municipalities](https://www.agvchapp.bfs.admin.ch) | FSO open government data, source must be cited |
| Municipality changes (mergers) 2010–2026 | FSO, [historicised list of municipalities](https://www.bfs.admin.ch/bfs/de/home/grundlagen/agvch/historisiertes-gemeindeverzeichnis.html) | FSO open government data, source must be cited |
