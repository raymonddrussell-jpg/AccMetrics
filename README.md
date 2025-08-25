# AccMetrics

Accountability Metrics & Projections with a friendly Streamlit UI and a batch CLI.

## One‑click (Windows)

1. Double‑click **AccMetrics_Windows_OneClick.bat**.  
   It will create a virtual environment, install requirements, then launch the app in your browser.

## One‑click (Mac)

1. Right‑click **AccMetrics_Mac.command** → Open. (You may need to allow it in Security & Privacy.)  
   It will create a virtual environment, install requirements, then launch the app in your browser.

## Manual
```bash
# create venv (Windows)
python -m venv .venv
.venv\Scripts\python -m pip install -U pip
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py

# create venv (Mac/Linux)
python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
streamlit run app.py
```

## CLI
```bash
python cli.py data1.csv data2.xlsx --cutmap cuts.csv --out results
```
