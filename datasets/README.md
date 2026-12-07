# Datasets

All data here is **real, published data**. Nothing is simulated.

| File | Rows | What it is |
|---|---:|---|
| `market_prices.csv` | 74,713 | **Weekly state price** per crop + state + week (25 states, 2002–2026). Used to train the price and supply models. Columns: `date` (Monday of the week), `crop`, `market`, `location` (state), `price` (₹/quintal, median of the reporting mandis), `arrivals_tonnes` (total arrivals of the mandis that reported them), `n_markets` (how many mandis reported), `source` |
| `mandi_prices_weekly.csv.gz` | 219,627 | **Weekly price per mandi** for the 5 app states. Used for "Compare mandis" and loaded into MySQL. Columns: `week_start`, `crop`, `state`, `district`, `market`, `price`, `arrivals_tonnes`, `source` |
| `places.csv` | 2,518 | **Places** for distances in the 5 app states: towns and cities (GeoNames, CC BY 4.0) and the centre of every Census 2011 district (DataMeet, MIT). Columns: `state`, `name`, `kind` (town / district), `lat`, `lng` |
| `weather.csv.gz` | 218,375 | **Daily weather** per state from NASA POWER, 2003–2026. Columns: `date`, `location`, `temperature` (°C), `humidity` (%), `rainfall_mm`, `source` |
| `data_quality_report.json` | – | Exact source URLs and commits, rows per source, rows removed by each cleaning rule, and coverage per crop + state |
| `crop_dataset/` | – | PlantVillage leaf photos (downloaded by `download_plantvillage.py`, not stored in git) |

## Where the data comes from

- **Mandi prices and arrivals:** Agmarknet, Directorate of Marketing & Inspection, Ministry of Agriculture,
  Government of India (agmarknet.gov.in), also published on data.gov.in under the Government Open Data
  License – India. `build_datasets.py` downloads public copies of this data from GitHub projects that
  collected it from Agmarknet / data.gov.in. Each copy is **pinned to an exact commit**, so the dataset can
  be rebuilt identically. The URLs and commits are in `data_quality_report.json`.
- **Weather:** NASA POWER (power.larc.nasa.gov), daily, Agroclimatology community, one point per state.
- **Leaf photos:** PlantVillage (Hughes & Salathé, 2015), github.com/spMohanty/PlantVillage-Dataset.

## Scripts

| Script | What it does |
|---|---|
| `python datasets/build_datasets.py` | Downloads the sources (cached in `datasets/raw/`, not in git) and cleans and builds the three files above. The cleaning steps are described in [docs/ML.md](../docs/ML.md#11-mandi-prices-and-arrivals-agmarknet-government-of-india). |
| `python datasets/update_prices.py` | Adds the **newest daily mandi prices** from the data.gov.in API into the database (needs a free key: `DATA_GOV_IN_API_KEY` in `.env`). Options: `--days 14`, `--state Karnataka`, or `--csv file.csv` to import a downloaded Agmarknet CSV. |
| `python datasets/download_plantvillage.py` | Downloads the leaf photos for the 17 supported classes into `crop_dataset/`. |

## How fresh is it?

The newest week in the included data is **30 Nov 2026**:
- **Tomato, Onion, Potato:** recent prices for all 5 app states.
- **Arecanut:** main-grade (Rashi/Chali) prices only up to Jun 2021 in Karnataka; newer public records are
  by-product grades (Sippegotu etc.), which are dropped. No forecast until newer prices are added.
- **Coconut, Coffee, Cardamom, flowers, leafy greens:** no reliable mandi prices (see Copra for coconut). They can
  still be listed and sold.
- **Other crops:** the newest prices are from Aug 2026 or older, so the app does not forecast them until newer
  prices are added (Admin → Market Data, or `update_prices.py`).
- **Mandi arrivals** (supply): the newest arrivals data is from **July 2026**.
