"""Stage 1: download the raw data into data/raw/.

Downloads
1. Federal vote results by municipality (FSO, via opendata.swiss): one JSON file
   per voting day, from 2010 to LAST_VOTE_DATE.
2. The Swissvotes dataset (one CSV, one row per federal vote).
3. FSO regional portraits 2021: key figures of all municipalities (one CSV, plus
   a small .ods file with the indicator labels).
4. FSO historicised list of municipalities: all changes (mergers, splits, canton
   changes, renamings) from 2010 to 1 January 2026, as one CSV.
5. FSO spatial classifications of municipalities on 1 January 2021, including
   language region and urban/rural type, as one CSV.

Files that already exist are NOT downloaded again, so the raw data stays exactly
as first downloaded (data/raw/ is never edited). Delete a file to re-download it.

Run from the repository root:  python code/01_get_data.py
"""

import json

import requests

from helpers import (
    FSO_VOTES_DIR,
    HTTP_HEADERS,
    MUNICIPALITY_LIST_DIR,
    REGIONAL_PORTRAITS_DIR,
    SPATIAL_CLASSIFICATIONS_DIR,
    SWISSVOTES_DIR,
)

# --- Settings -----------------------------------------------------------------

# opendata.swiss catalogue entry ("CKAN" is the software behind opendata.swiss;
# its API returns the list of files in a dataset as JSON).
CATALOGUE_URL = "https://ckan.opendata.swiss/api/3/action/package_show"
DATASET_ID = "echtzeitdaten-am-abstimmungstag-zu-eidgenoessischen-abstimmungsvorlagen"

SWISSVOTES_URL = "https://swissvotes.ch/page/dataset/swissvotes_dataset.csv"

# Regional portraits 2021 (FSO). Dataset page:
# https://opendata.swiss/de/dataset/regionalportrats-2021-kennzahlen-aller-gemeinden
# "master" is the data (CSV), "appendix" the .ods file with labels and notes.
REGIONAL_PORTRAITS_CSV_URL = "https://dam-api.bfs.admin.ch/hub/api/dam/assets/16484444/master"
REGIONAL_PORTRAITS_LABELS_URL = "https://dam-api.bfs.admin.ch/hub/api/dam/assets/16484444/appendix"

# Historicised list of municipalities (FSO). The FSO page
# https://www.bfs.admin.ch/bfs/de/home/grundlagen/agvch/historisiertes-gemeindeverzeichnis.html
# points to its application https://www.agvchapp.bfs.admin.ch, whose "mutations"
# export lists every change between two dates (dates as DD-MM-YYYY).
MUNICIPALITY_CHANGES_URL = "https://www.agvchapp.bfs.admin.ch/api/communes/mutations"
MUNICIPALITY_CHANGES_PERIOD = {"startPeriod": "01-01-2010", "endPeriod": "01-01-2026"}

# Spatial classifications (FSO), from the same application. We use the file for
# 1 January 2021 because it has the same municipalities as the regional portraits
# and contains language region SPRGEB2016 and urban/rural type STALAN2012. The
# files for 2026 only have the later versions, SPRGEB2020 and STALAN2020.
# labelLanguages adds the category names next to the numeric codes.
SPATIAL_CLASSIFICATIONS_URL = "https://www.agvchapp.bfs.admin.ch/api/communes/levels"
SPATIAL_CLASSIFICATIONS_PARAMS = {"date": "01-01-2021", "labelLanguages": "en,de"}

FIRST_VOTE_DATE = "2010-01-01"
# Last voting day with final results when the data was downloaded (7 Nov 2026).
# The catalogue already lists 29 Nov 2026, but that file has no results yet.
# A fixed date (rather than "today") keeps the download reproducible.
LAST_VOTE_DATE = "2026-09-27"


def download(url, path, params=None):
    """Download url to path, unless path already exists. Returns True if downloaded."""
    if path.exists():
        return False
    response = requests.get(url, params=params, headers=HTTP_HEADERS, timeout=120)
    response.raise_for_status()  # stop with an error if the server did not answer 200 OK
    path.write_bytes(response.content)
    return True


# --- 1. FSO vote results ---------------------------------------------------------

FSO_VOTES_DIR.mkdir(parents=True, exist_ok=True)

response = requests.get(CATALOGUE_URL, params={"id": DATASET_ID}, headers=HTTP_HEADERS, timeout=60)
response.raise_for_status()
resources = response.json()["result"]["resources"]

# Each resource is one voting day; "coverage" holds its date as YYYY-MM-DD.
# Dates in this format can be compared as text.
voting_days = [
    r for r in resources
    if r["format"] == "JSON" and FIRST_VOTE_DATE <= r["coverage"] <= LAST_VOTE_DATE
]
voting_days = sorted(voting_days, key=lambda r: r["coverage"])
print(f"Catalogue lists {len(resources)} files; {len(voting_days)} voting days "
      f"between {FIRST_VOTE_DATE} and {LAST_VOTE_DATE}.")

n_new = 0
for r in voting_days:
    date = r["coverage"].replace("-", "")
    # Older files have URLs ending in ".../master", so we name files by date
    # using the FSO's own naming pattern.
    path = FSO_VOTES_DIR / f"sd-t-17-02-{date}-eidgAbstimmung.json"
    if download(r["url"], path):
        n_new += 1
        print(f"  downloaded {path.name}")
print(f"FSO: {n_new} new files, {len(voting_days) - n_new} already present.")

# Check: every file is valid JSON, belongs to the expected day, and has final
# results for every ballot measure ("vorlageBeendet" = counting finished).
for r in voting_days:
    date = r["coverage"].replace("-", "")
    path = FSO_VOTES_DIR / f"sd-t-17-02-{date}-eidgAbstimmung.json"
    with open(path, encoding="utf-8") as f:
        content = json.load(f)
    assert content["abstimmtag"] == date, f"{path.name}: file is for {content['abstimmtag']}"
    for measure in content["schweiz"]["vorlagen"]:
        assert measure["vorlageBeendet"], f"{path.name}: measure {measure['vorlagenId']} not final"

fso_files = sorted(FSO_VOTES_DIR.glob("*.json"))
fso_mb = sum(p.stat().st_size for p in fso_files) / 1e6
largest_mb = max(p.stat().st_size for p in fso_files) / 1e6
print(f"FSO: {len(fso_files)} files, {fso_mb:.0f} MB in total, largest {largest_mb:.1f} MB. All checks passed.")

# --- 2. Swissvotes -------------------------------------------------------------

SWISSVOTES_DIR.mkdir(parents=True, exist_ok=True)
swissvotes_path = SWISSVOTES_DIR / "swissvotes_dataset.csv"
if download(SWISSVOTES_URL, swissvotes_path):
    print(f"Swissvotes: downloaded {swissvotes_path.name}")
else:
    print(f"Swissvotes: {swissvotes_path.name} already present")
print(f"Swissvotes: {swissvotes_path.stat().st_size / 1e6:.1f} MB")

# --- 3. Regional portraits 2021 ------------------------------------------------

REGIONAL_PORTRAITS_DIR.mkdir(parents=True, exist_ok=True)
portrait_files = {
    REGIONAL_PORTRAITS_DIR / "ts-x-21.03.01.csv": REGIONAL_PORTRAITS_CSV_URL,
    REGIONAL_PORTRAITS_DIR / "ts-x-21.03.01_labels.ods": REGIONAL_PORTRAITS_LABELS_URL,
}
for path, url in portrait_files.items():
    status = "downloaded" if download(url, path) else "already present"
    print(f"Regional portraits: {path.name} {status} ({path.stat().st_size / 1e6:.2f} MB)")

# --- 4. Historicised list of municipalities ----------------------------------------

MUNICIPALITY_LIST_DIR.mkdir(parents=True, exist_ok=True)
changes_path = MUNICIPALITY_LIST_DIR / "municipality_changes_2010_2026.csv"
status = "downloaded" if download(MUNICIPALITY_CHANGES_URL, changes_path, params=MUNICIPALITY_CHANGES_PERIOD) else "already present"
with open(changes_path, encoding="utf-8-sig") as f:
    lines = f.read().splitlines()
# Check: the file is the expected table, and covers the requested period.
assert lines[0].startswith("MutationNumber,MutationDate"), f"{changes_path.name}: unexpected content"
dates = sorted({line.split(",")[1] for line in lines[1:]}, key=lambda d: d[6:] + d[3:5] + d[:2])
print(f"Municipality changes: {changes_path.name} {status}, {len(lines) - 1} rows, "
      f"changes dated {dates[0]} to {dates[-1]}.")

# --- 5. Spatial classifications ----------------------------------------------------

SPATIAL_CLASSIFICATIONS_DIR.mkdir(parents=True, exist_ok=True)
classifications_path = SPATIAL_CLASSIFICATIONS_DIR / "municipality_classifications_2021_01_01.csv"
status = "downloaded" if download(SPATIAL_CLASSIFICATIONS_URL, classifications_path, params=SPATIAL_CLASSIFICATIONS_PARAMS) else "already present"
with open(classifications_path, encoding="utf-8-sig") as f:
    lines = f.read().splitlines()
# Check: the file has the two variables we need and all 2,172 municipalities of
# 1 January 2021, the same number as the regional portraits.
columns = lines[0].split(",")
assert "BfsCode" in columns, f"{classifications_path.name}: municipality number is missing"
assert "SPRGEB2016" in columns and "STALAN2012" in columns, f"{classifications_path.name}: variables are missing"
assert len(lines) - 1 == 2172, f"{classifications_path.name}: {len(lines) - 1} municipalities, expected 2172"
print(f"Spatial classifications: {classifications_path.name} {status}, {len(lines) - 1} municipalities, "
      f"{classifications_path.stat().st_size / 1e6:.2f} MB. Checks passed.")
