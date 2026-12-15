# Predicting the map before the vote: Swiss municipalities in federal votes

This project predicts, before any results are known, how far each Swiss municipality's yes-share will be from the national yes-share in a federal vote (144 votes, 2010–2026, about 2,100 municipalities). It compares a benchmark (the municipality's average gap in earlier votes) with weighted and ridge regressions and a small neural network, and tests whether the characteristics of the ballot measure (party recommendations, policy area) improve the prediction.

## Install

Written for Python 3.12 (the Nuvolos workspace).

The results were produced with Python 3.14.10, pandas 3.1.1, numpy 2.5.4, scikit-learn 1.9.1, matplotlib 3.11.2 (also requests 2.34.2, odfpy 1.4.1, jupyter 1.1.1). All of these versions are available for Python 3.12 (checked on 15 December 2026). `requirements.txt` does not pin versions, except scikit-learn ≥ 1.7, needed for voter weights in the neural network.

```
pip install -r requirements.txt
```

## Run, in order (from the repository root)

| Step | Command | Time | Produces |
|---|---|---|---|
| 1 | `python code/01_get_data.py` | under 1 min (data already present); a few minutes for a full download | `data/raw/`: vote results, Swissvotes, regional portraits, municipality changes, spatial classifications |
| 2 | `python code/02_clean.py` | about 40 s | `data/processed/`: `votes.csv`, `municipal_results.csv`, `municipal_profile.csv`, `national_party_shares_2019.csv`, `model_table.csv`, `cantonal_recommendations.csv` |
| 3 | `jupyter nbconvert --to notebook --execute --inplace code/03_model.ipynb` (or run all cells in Jupyter) | about 6 min | models 0–4, checks and robustness check; `data/processed/`: `predictions.csv`, `model_comparison.csv`, `per_vote_errors.csv`, `robustness.csv`, `ridge_coefficients.csv`, `bootstrap.csv` |
| 4 | `jupyter nbconvert --to notebook --execute --inplace code/04_figures.ipynb` (or run all cells in Jupyter) | under 1 min | `figures/`: figures a–e (`fig_*.png`) and tables (`table_*.csv`) used in the paper |

Each step reads only what the previous steps saved, so any step can be rerun on its own. Times measured on a laptop. Random seeds are fixed, so the results are the same on every run.

**The data is committed** (`data/raw/` and `data/processed/`), so steps 2–4 can be run without downloading anything. `01_get_data.py` skips every file that already exists; delete a file to download it again. The data is frozen: the 2026 vote results were downloaded on 7 November 2026. Nine votes of 2026 were still marked provisional by the FSO at that date (counted, not yet validated); re-downloaded on 30 November 2026, the files were identical.

`docs/data_dictionary.md` describes every processed table and column; `docs/proposal.md` is the approved project proposal.

## Data sources

Terms as listed in the [opendata.swiss catalogue](https://opendata.swiss/en/terms-of-use) on 30 November 2026 (the category of each file is in brackets).

| Data | Source | Terms of use |
|---|---|---|
| Federal vote results by municipality, 2010–2026 | Federal Statistical Office (FSO), [Real-time data on federal popular votes](https://opendata.swiss/de/dataset/echtzeitdaten-am-abstimmungstag-zu-eidgenoessischen-abstimmungsvorlagen); [codebook](https://bfspoku.github.io/wd-poku/codebook_popvotes.html) | "Open use. Use for commercial purposes requires permission of the data owner." (`terms_ask`): free non-commercial use; citing the source is recommended. |
| Municipal profile 2019: population, age, foreign residents, party shares in the 2019 National Council election | FSO, [Regional portraits 2021: key data of all communes](https://opendata.swiss/de/dataset/regionalportrats-2021-kennzahlen-aller-gemeinden) | "Open use. Must provide the source." (`terms_by`): the source (author, title, link) must be cited. |
| Municipality changes (mergers) 2010–2026 | FSO, [Historicised list of municipalities of Switzerland](https://opendata.swiss/de/dataset/historisiertes-gemeindeverzeichnis-der-schweiz) ("Mutationen der Gemeinden") | "Open use." (`terms_open`): citing the source is recommended. |
| Language region and urban/rural type (1 January 2021) | FSO, same dataset ("Raumgliederungen der Gemeinden"), file for 1 January 2021 | "Open use." (`terms_open`): citing the source is recommended. |
| Policy area, type of measure, party recommendations | [Swissvotes dataset](https://swissvotes.ch/page/dataset) (Année Politique Suisse, University of Bern) | Creative Commons Attribution 4.0 International (CC BY 4.0): free use, attribution required. |
