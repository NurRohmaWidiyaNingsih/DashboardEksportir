# CLAUDE.md

Reference guide for AI agents working in `DashboardEksportir`.

## Project Overview

**Dashboard Eksportir & Nilai Ekspor Regional V** is an Indonesian-language Streamlit analytics dashboard for **Regional V** (`JAWA TIMUR`, `BALI`, `NUSA TENGGARA BARAT`, `NUSA TENGGARA TIMUR`). It combines:

1. **BPS 2020 Exporter Directory** (`Data Eksportir Wilayah Regional V Tahun 2020 (BPS).xlsx`) — company profiles, districts (`kabupaten_kota`), contact details, commodity categories, and duplicate/data-quality auditing.
2. **Export Revenue / Value Data** (`export_recap_2025.xlsx` or other local `.csv`/`.xlsx`/`.parquet` files, with a synthetic fallback) — export values in USD by province, destination country, and commodity cluster.

## Tech Stack & Running Locally

Dependencies are listed in `requirements.txt`:
- `streamlit`
- `pandas`
- `openpyxl`
- `plotly`
- `pyarrow`

Commands:
```powershell
pip install -r requirements.txt
streamlit run app.py
```

There is no automated test suite in the repository. After editing Python files, verify syntax/imports (e.g. `python -m py_compile app.py charts.py data_loader.py`) and test the UI via `streamlit run app.py`.

## Repository Structure

- `app.py` — Streamlit page config, custom CSS theme, data loading orchestration, and the 5 dashboard tabs (`View Provinsi`, `View Negara`, `Ringkasan Direktori`, `Direktori & Prospek`, `Audit Kualitas`).
- `data_loader.py` — File discovery (`find_workbook`, `find_export_files`), BPS directory cleaning & deduplication (`load_data`), and export revenue loading/normalization/estimation (`load_export_data`).
- `charts.py` — Plotly figure builders and shared styling/color palettes.
- `requirements.txt` — Python package dependencies.
- `Data Eksportir Wilayah Regional V Tahun 2020 (BPS).xlsx` — Primary BPS exporter directory workbook (contains `Ringkasan` plus 41 regional/city sheets).
- `export_recap_2025.xlsx` — Export value recap workbook (sheets include `Country_by_Province`, `Cluster_by_Province`, `Cluster_Matrix`, `Top_Clusters`, `Top_Countries`, `HS_by_Province`, `Top10_HS`, `HS_Detail`, `Reconciliation`, `Cluster_Definitions`, `Notes`).

## Data Loading & Architecture

### 1. BPS Directory (`load_data` in `data_loader.py`)
- `find_workbook()` looks for `Data Eksportir Wilayah Regional V Tahun 2020 (BPS).xlsx` in `data/` first, then in the project root.
- `load_data(file_path, modified_time)` is decorated with `@st.cache_data` (using `modified_time` in the cache key so file edits bust the cache).
- Reads all sheets **except** `Ringkasan` (case-insensitive) and normalizes `REQUIRED_COLUMNS`:
  `company_name`, `province`, `kabupaten_kota`, `address`, `contact`, `telp`, `fax`, `email`, `website`, `Verifikasi`, `Kategori`.
- Cleaning & enrichment in `_clean_sheet()`:
  - Strips leading punctuation/single-letter prefixes and extra whitespace from `company_name` (keeps `raw_company_name` for audit).
  - Normalizes `telp` and `fax` to digits only (`_clean_number`, handling scientific notation).
  - Extracts missing `email` values from `contact` via `EMAIL_PATTERN` (keeps `raw_email` for audit).
  - Prepends `https://` to `website` if missing.
  - Splits semicolon-separated `Kategori` into `category_list` (defaults to `["Tidak Terklasifikasi"]`) and classifies `exporter_type`:
    - `Spesialis (1 Kategori)`
    - `Multi-Sektor (2-3 Kategori)`
    - `Generalis / Trading House (>3 Kategori)`
- Duplicate detection in `_mark_duplicates()` sets `is_potential_duplicate` when rows share normalized `(company_name, kabupaten_kota)` or `(telp, address)`.

### 2. Export Revenue (`load_export_data` in `data_loader.py`)
- `find_export_files()` scans `data/` and the project root for `.csv`, `.xlsx`, `.parquet` files, ignoring `FILE_NAME` and Excel lock files (`~$*`).
- `load_export_data(files_signature, cluster_counts)` returns `(country_data, cluster_data, route_data, export_source, is_estimated)` using a 3-tier precedence:
  1. **Recap Workbook (`.xlsx` with `Country_by_Province` & `Cluster_by_Province`)**: Used for `export_recap_2025.xlsx`. Province-country and province-cluster totals are actual (`is_estimated = False` at dataset level), while `route_data` (`province × destination × cluster_name`) is **estimated** by multiplying country-province revenue by each cluster's share within that province (`routes["is_estimated"] = True`).
  2. **Local Transaction Files (`.csv`, `.xlsx`, `.parquet`)**: Matched via flexible column aliases in `_normalize_export_columns()` (`province`, `destination`, `cluster_name`, `value_usd`). Produces actual route-level figures (`routes["is_estimated"] = False`).
  3. **Synthetic Fallback (`_generate_estimated_exports`)**: Triggered when no valid export files exist; generates demo figures from directory cluster counts (`is_estimated = True`).
- Province and cluster names are standardized via `PROVINCE_ALIASES` (`REGIONAL_PROVINCES`) and `CLUSTER_ALIASES` (`EXPORT_CLUSTERS`).

## UI & Visualization Conventions

- **Language**: All UI headings, labels, tooltips, warnings, and docstrings are in **Indonesian**. Maintain Indonesian copy for user-facing text.
- **Transparency on Estimates**: Whenever `is_estimated` is `True` (either dataset-wide or on `route_data`), `app.py` and `charts.py` explicitly inform the user that segment-level values are estimates rather than actual transaction records. Preserve these disclaimers.
- **Styling (`app.py` & `charts.py`)**:
  - `app.py` defines a blue/slate CSS theme via `st.markdown(..., unsafe_allow_html=True)` and passes `width="stretch"` to `st.plotly_chart`, `st.dataframe`, and `st.download_button`.
  - `charts.py` centralizes the blue palette (`COLORS`, `BLUE_SEQUENCE`, `PROVINCE_COLORS`, `EXPORTER_COLORS`) and `_style(fig, height)` layout helper.
  - Note: `cooccurrence_heatmap()` and `province_revenue_contribution()` are defined in `charts.py` as available chart functions but are not currently rendered in `app.py`.
