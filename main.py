# Runs the whole project: the five steps of the README, in order.
# Run from the repository root: python main.py

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# file, what it does, how long it takes
steps = [
    ("code/01_get_data.py", "download the data", "a few seconds, about 25 s for a full download"),
    ("code/02_clean.py", "clean the data", "about 20 s"),
    ("code/03_model.ipynb", "models", "5 to 8 min"),
    ("code/03b_additional.ipynb", "additional versions of the models", "1 to 2 min"),
    ("code/04_figures.ipynb", "figures and tables", "about 20 s"),
]

start = time.time()
for number, (file, description, duration) in enumerate(steps, start=1):
    # flush, so that the line appears before the output of the step
    print(f"Step {number} of {len(steps)}: {description} ({duration})", flush=True)

    # sys.executable is the Python that runs this file, so every step uses the same one
    if file.endswith(".ipynb"):
        command = [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace", file]
    else:
        command = [sys.executable, file]
    subprocess.run(command, cwd=ROOT, check=True)  # check=True: stop if a step fails

minutes = (time.time() - start) / 60
print(f"All steps finished in {minutes:.1f} minutes")
