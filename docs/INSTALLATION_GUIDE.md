# Installation & Startup Guide

## Hardware & Software Prerequisites
- **OS:** Windows 10 or Windows 11 (64-bit)
- **RAM:** 8 GB minimum (tested on standard laptop hardware without dedicated GPU)
- **Python:** Python 3.12+ (tested on Python 3.14.5)
- **Browser:** Chrome, Edge, or Firefox (modern ES6+ support)

---

## Automated Installation

Run from the project root `D:\AgriMandi_Intelligence\`:

```bat
setup.bat
```

## Manual Step-by-Step Installation

```bat
cd /d D:\AgriMandi_Intelligence
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\setup_database.py
.venv\Scripts\python.exe scripts\generate_svg_assets.py
.venv\Scripts\python.exe scripts\seed_demo_data.py
.venv\Scripts\python.exe scripts\train_models.py
```

> **Windows Smart App Control Note:** If your Windows policy restricts unsigned Cython extensions in SQLAlchemy 2.1 or Pandas 3.x, `requirements.txt` pins `sqlalchemy>=2.0.35,<2.1` and `pandas>=2.2.3,<3.0`. Installing SQLAlchemy with `--no-binary sqlalchemy` uses pure-Python mode cleanly.

---

## Creating Accounts

- **Administrator (CLI only):**
  ```bat
  .venv\Scripts\python.exe scripts\create_admin.py
  ```
- **Optional Local Demo Farmer & Trader Accounts:**
  ```bat
  .venv\Scripts\python.exe scripts\seed_demo_accounts.py
  ```
- **Self-Service Farmer / Trader Registration:** Visit `http://127.0.0.1:8000/register`.

---

## Real External Data APIs Configuration

Edit `.env` (never commit `.env` to Git):

```ini
DEMO_MODE=false
DATA_GOV_API_KEY=your_data_gov_api_key
DATA_GOV_RESOURCE_ID=9ef84268-d588-465a-a308-a864a43d0070
CEDA_API_KEY=your_ceda_api_key
OSRM_BASE_URL=https://router.project-osrm.org
```

## Importing Custom CSV / Excel Datasets

- **Via Admin UI:** Log in as Admin → `/admin` → Upload `.csv` or macro-free `.xlsx`.
- **Via CLI:**
  ```bat
  .venv\Scripts\python.exe scripts\import_history.py path\to\mandi_history.csv --mode real
  ```

## Running the Automated Scheduler

The FastAPI server starts APScheduler automatically when `SCHEDULER_ENABLED=true`, or you can run the standalone scheduler via:

```bat
run_scheduler.bat
```
