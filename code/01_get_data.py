# Downloads the raw data into data/raw/.
# Files that are already there are not downloaded again. To get a new version, delete the file first
# (for the vote results, the whole folder).
# Run from the repository root: python code/01_get_data.py

import json
import sys
import zipfile

import requests

from helpers import (BOUNDARIES_DIR, FSO_VOTES_DIR, MUNICIPALITY_LIST_DIR, REGIONAL_PORTRAITS_DIR,
                     SPATIAL_CLASSIFICATIONS_DIR, SWISSVOTES_DIR)

# without a User-Agent, opendata.swiss answers with error 403
HEADERS = {"User-Agent": "ada-2026-swiss-votes (student project, HEC Lausanne)"}

FIRST_VOTE_DATE = "2010-01-01"
LAST_VOTE_DATE = "2026-09-27"  # last vote with results when I downloaded the data (7 Nov 2026)
N_VOTING_DAYS = 52  # number of voting days up to this date, one file each


def download(url, path, params=None):
    if path.exists():
        print("already there:", path.name)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(url, params=params, headers=HEADERS, timeout=120)
    response.raise_for_status()  # stop if the download failed
    path.write_bytes(response.content)
    print("downloaded:", path.name)


# 1. Vote results by municipality, one JSON file per voting day.
# The links are not regular, so I take them from the opendata.swiss catalogue.
# To download the vote results again, delete the folder data/raw/fso_votes/.
n_files = len(list(FSO_VOTES_DIR.glob("*.json")))
if n_files == N_VOTING_DAYS:
    print(f"already there: {n_files} vote files")
elif n_files > 0:  # for example if a download was interrupted
    sys.exit(f"expected {N_VOTING_DAYS} vote files, found {n_files}: delete data/raw/fso_votes/ and run 01 again")
else:
    catalogue = requests.get(
        "https://ckan.opendata.swiss/api/3/action/package_show",
        params={"id": "echtzeitdaten-am-abstimmungstag-zu-eidgenoessischen-abstimmungsvorlagen"},
        headers=HEADERS, timeout=60)
    catalogue.raise_for_status()

    for resource in catalogue.json()["result"]["resources"]:
        day = resource["coverage"]  # YYYY-MM-DD, so dates can be compared as text
        if resource["format"] == "JSON" and FIRST_VOTE_DATE <= day <= LAST_VOTE_DATE:
            date = day.replace("-", "")
            path = FSO_VOTES_DIR / f"sd-t-17-02-{date}-eidgAbstimmung.json"
            download(resource["url"], path)

            # check that the file is for the right day
            with open(path, encoding="utf-8") as f:
                content = json.load(f)
            assert content["abstimmtag"] == date

# 2. Swissvotes: topic, type and party recommendations of every vote
download("https://swissvotes.ch/page/dataset/swissvotes_dataset.csv",
         SWISSVOTES_DIR / "swissvotes_dataset.csv")

# 3. Regional portraits 2021: municipal profile, and the labels of the indicators
portraits_url = "https://dam-api.bfs.admin.ch/hub/api/dam/assets/16484444/"
download(portraits_url + "master", REGIONAL_PORTRAITS_DIR / "ts-x-21.03.01.csv")
download(portraits_url + "appendix", REGIONAL_PORTRAITS_DIR / "ts-x-21.03.01_labels.ods")

# 4. Municipality changes (mergers) from 2010 to 2026
download("https://www.agvchapp.bfs.admin.ch/api/communes/mutations",
         MUNICIPALITY_LIST_DIR / "municipality_changes_2010_2026.csv",
         params={"startPeriod": "01-01-2010", "endPeriod": "01-01-2026"})

# 5. Language region and urban/rural type on 1 January 2021,
# the same municipalities as in the regional portraits
download("https://www.agvchapp.bfs.admin.ch/api/communes/levels",
         SPATIAL_CLASSIFICATIONS_DIR / "municipality_classifications_2021_01_01.csv",
         params={"date": "01-01-2021", "labelLanguages": "en,de"})

# 6. Simplified boundaries of the municipalities and lakes on 1 January 2025, for the map.
# The zip has many versions of the map, I only keep the two files that I need.
boundary_files = ["Communes_K4_20250101_2056.geojson", "Lacs_K4_20250101_2056.geojson"]
if (BOUNDARIES_DIR / boundary_files[0]).exists() and (BOUNDARIES_DIR / boundary_files[1]).exists():
    print("already there: boundaries")
else:
    zip_path = BOUNDARIES_DIR / "boundaries.zip"
    download("https://dam-api.bfs.admin.ch/hub/api/dam/assets/34367751/master", zip_path)
    with zipfile.ZipFile(zip_path) as z:
        for name in boundary_files:
            content = z.read("ag-b-00.03-875-gg25/Historized boundaries K4 20250101/" + name)
            (BOUNDARIES_DIR / name).write_bytes(content)
    zip_path.unlink()
