# Machine learning in Agri Shop: data, models, accuracy and limits

Every number on this page comes from `ai_engine/model_metadata.json`, which is written by the training scripts.
The same numbers appear in the app under **Admin → Model Accuracy**. After retraining, both update automatically.

| What the farmer sees | Model | Trained on | Code |
|---|---|---|---|
| **Price forecast** for 1, 2 and 4 weeks, with a likely range | XGBoost regression | Real weekly Agmarknet mandi prices + NASA POWER weather | `ai_engine/price_prediction/` |
| **Market supply**: will LESS / NORMAL / MORE produce than usual reach the mandis? | Random Forest classifier + regressor | Real weekly Agmarknet arrivals (tonnes) | `ai_engine/demand_prediction/` |
| **Leaf health check** from a photo | MobileNetV2 CNN (transfer learning), run with ONNX Runtime | PlantVillage leaf photos (17 classes) | `ai_engine/crop_detection/` |
| **"Should I sell now?"** advice | Clear rules that combine the three models + weather | – | `ai_engine/decision_engine/selling_advisor.py` |
| Product suggestions for buyers | Content-based filtering (cosine similarity) | The marketplace's own listings and orders | `ai_engine/recommendation/recommend.py` |

Nothing in the app is a fixed or hard-coded prediction. Every forecast is computed from the prices stored in the
database at the moment the farmer asks. When the data is too old, the app says so and does not guess.

---

## 1. The data

### 1.1 Mandi prices and arrivals (Agmarknet, Government of India)

Agmarknet (Directorate of Marketing & Inspection) publishes the daily price and arrival quantity reported by each
regulated market (mandi). The dataset is built by `python datasets/build_datasets.py` from these public copies of
Agmarknet / data.gov.in data. Each source is pinned to an exact commit, so the result can be rebuilt exactly:

| Source | Weekly mandi rows | What it is |
|---|---:|---|
| TOP Digital Twin long-history panel | 625,157 | Weekly arrival-weighted modal prices **and arrivals** for tomato, onion and potato, 2003–2026 (only real, non-imputed weeks) |
| FarmStat live feed | 52,160 | data.gov.in daily Agmarknet feed for tomato, onion and potato, aggregated to weeks, Jul–Nov 2026 |
| AGMARKNET ETL (2021) | 43,944 | Agmarknet daily prices, all states, 2021 |
| AgriPrice-Intelligence | 18,219 + 2,928 | data.gov.in "Variety-wise Daily Market Prices", Andhra Pradesh, Karnataka, Telangana (2002–2026) and Nashik |
| Crop-Price-Crash-Prediction | 12,737 | Agmarknet daily modal prices, Aug 2024 – Aug 2025 |

The exact URLs and commits are listed in `datasets/data_quality_report.json`.

**Cleaning**, the same rules in the builder and in the importer that adds newer prices:
1. Commodity names are mapped to the app's 39 price crops (`ai_engine/crops.py`), and state spellings are unified
   (e.g. Orissa → Odisha). **Arecanut** is kept only for the main traded grades (Rashi, Chali, Bette, Api, New
   variety, Saraku…). By-product grades such as Sippegotu, and rows with no variety at all, are dropped, because
   their prices differ 5–10× and would make the average meaningless.
2. Mandi names are cleaned: "KOLAR APMC" → "Kolar", and one spelling per mandi.
3. The same mandi + day from several copies is kept only once.
4. Daily → weekly: weeks start on **Monday**, and the weekly price is the **median** for that mandi.
5. Prices outside a sensible range for the crop are removed (3,743 rows). This catches prices entered per kg
   instead of per quintal.
6. A mandi price more than 2.5× above or below the other mandis of the same state that week is removed (7,195 rows).
7. A price that jumps more than 3× against the same mandi's neighbouring weeks is removed (238 rows).
8. **State weekly price = median of all reporting mandis**. State arrivals = total of the mandis that reported
   arrivals. `n_markets` = how many mandis reported.

Result: **924,645 weekly mandi rows** and **74,713 weekly state rows** (25 states). The app's database holds the
5 app states: 32,520 state weeks for all years, plus 54,123 individual mandi weeks since 2025 for "Compare mandis".

**How recent is the data?** A forecast needs a price from the last 6 weeks. With the included data (newest week:
30 Nov 2026):

| Crop | Recent enough for forecasts? |
|---|---|
| Tomato, Onion, Potato | Yes: all 5 states (Karnataka, Maharashtra, Tamil Nadu, Telangana, Andhra Pradesh) |
| Rice, Wheat, Maize, Mango, Banana, Chilli, Turmeric, Copra, Black Pepper, Ginger, Groundnut, Ragi, Jowar, Tur, Cotton, Jaggery, and the 19 other vegetables (beans, brinjal, cabbage, …) | No: newest prices are from Aug 2026 or older. The app explains this and asks the admin to add newer prices. |
| Arecanut | No: main-grade prices only up to Jun 2021 (Karnataka). Newer public records are by-product grades. |
| Flowers, leafy greens | — flower and leafy-green prices are rarely reported to Agmarknet for these states. Farmers can still list and sell them. |
| Coconut, Coffee, Cardamom | — no mandi prices: coconuts are sold per nut / per 1,000 nuts (see Copra instead), coffee and cardamom through curing works and Spices Board auctions. Farmers can still list and sell them. |

Newer prices can be added at any time: **Admin → Market Data** (upload an Agmarknet / data.gov.in CSV) or
`python datasets/update_prices.py` (needs a free data.gov.in API key). The models do **not** need retraining
for this. They read the newest prices from the database every time.

### 1.2 Weather (NASA POWER)

Daily temperature, humidity and rainfall from NASA POWER (power.larc.nasa.gov, Agroclimatology community), one point
per state, 2003–2026 (218,375 state-days). The price model uses 4-week averages. The live 7-day forecast in the
app comes from Open-Meteo. If it cannot be reached, the app shows the last recorded day and says that rain risk
was not checked.

### 1.3 Leaf photos (PlantVillage)

PlantVillage (Hughes & Salathé, Penn State, 2015; github.com/spMohanty/PlantVillage-Dataset) contains labelled
photos of healthy and diseased leaves. Check its licence before any commercial use. `python datasets/download_plantvillage.py` downloads only the crops the app supports: tomato (10 classes),
potato (3) and maize (4), so **17 classes** in total.

---

## 2. Price forecast: XGBoost (`ai_engine/price_prediction/`)

**Question it answers:** *"What will the average mandi price for my crop in my state be in 1, 2 and 4 weeks?"*

**Target.** The model predicts the log change from the latest weekly price: `log(price in h weeks / price now)`,
for h = 1, 2, 4. Predicting a *change* rather than a rupee amount lets one model learn from all crops and
price levels.

**Features** (23, all built by the same function for training and for live predictions):

| Group | Features |
|---|---|
| What and where | crop, state, perishable or not, horizon (1/2/4 weeks) |
| Season | week of year (as sine/cosine), month |
| Recent movement | change over the last 1, 2, 4 and 8 weeks |
| Price level | price vs its 4-, 12-, 26- and 52-week average; price vs the same week last year |
| Market behaviour | volatility over 12 weeks; how many of the last 12 weeks had a real price |
| Supply | arrivals vs the 52-week average; arrivals change over 4 weeks |
| Weather | 4-week average temperature, rainfall and humidity |

**Training.**
- Time-based split, never shuffled:
  - **train** = all weeks before 2022 (123,900 rows);
  - **validation** = 2022 (6,262);
  - **test** = 2023 → Nov 2026 (35,986). The model never saw these weeks.
- Rows whose future week crosses a split boundary are removed, so no information leaks from the future.
- XGBoost: max depth 5, learning rate 0.03, subsampling 0.8, early stopping on the validation year.
- **Shrinkage.** On the validation year, the script finds how much of the predicted change to keep for each crop
  and horizon (for example 60% for onion at 1 week). This stops the model from over-reacting.
- **Likely range.** The 10th and 90th percentiles of the real test errors for that crop and horizon. The farmer
  sees "likely between ₹A and ₹B". About 8 in 10 past outcomes fell inside such a range.
- The final model is retrained on all data with the same settings.

**Accuracy on the test years (2023 → Nov 2026), app states.**
- *MAPE* = average % error.
- *Same-as-now* = the simple guess "the price will not change". A forecast is only useful if it beats this guess.
- *Skill* = how much smaller the model's error is than that guess.

| Horizon | MAPE | Same-as-now MAPE | Skill | Direction right (up/down) | Within ±10% |
|---|---:|---:|---:|---:|---:|
| 1 week | 13.6% | 14.2% | 5.8% | 61.7% | 56.0% |
| 2 weeks | 17.6% | 18.9% | 7.0% | 63.9% | 44.8% |
| 4 weeks | 23.5% | 27.9% | 15.1% | 69.0% | 35.7% |

By crop (app states, test years):

| Crop | 1 week MAPE (same-as-now) | 4 weeks MAPE (same-as-now) | 4-week direction right |
|---|---|---|---:|
| Tomato | 15.6% (16.0%) | 32.8% (42.8%) | 73.9% |
| Onion | 8.8% (8.9%) | 18.6% (20.1%) | 65.7% |
| Potato | 10.0% (10.8%) | 10.3% (11.5%) | 69.6% |
| Beans | 13.6% (14.2%) | 20.5% (24.9%) | 76.7% |
| Carrot | 18.8% (20.6%) | 24.3% (27.4%) | 72.5% |
| Cabbage | 27.0% (29.5%) | 29.3% (32.3%) | 69.9% |
| Groundnut | 7.8% (8.4%) | 7.8% (8.9%) | 72.3% |
| Chilli | 23.0% (27.8%) | 22.5% (28.8%) | 60.6% |
| Tur (Red Gram) | 5.8% (6.0%) | 8.9% (9.6%) | 68.8% |
| Cotton | 3.6% (3.6%) | 4.8% (4.6%) | 55.8% |
| Maize | 5.3% (4.9%) | 9.2% (8.9%) | 69.0% |

Crops with fewer than 20 test weeks in the app states are not listed. For cotton and maize the model is no
better than "no change": their prices move slowly, so the likely range is the useful part.

**Guard:** for a crop and horizon where the model did worse than "no change" on the test years (at least 20 test
weeks, e.g. brinjal at 4 weeks), the app does not use the model: it shows today's price as the expected price, with
the likely range, and says so.

**What this means, honestly.**
- Vegetable prices in India are very volatile. Tomato can double or halve within a month. No model predicts
  that exactly.
- At **1 week**, the model is only slightly better than "no change". Its main value is the **likely range**.
- At **4 weeks**, it is clearly better than "no change" (15.1% smaller error). It gets the **direction right about
  7 times in 10**, which is what matters for a sell-or-wait decision.
- So the app always shows the likely range and a reliability note ("about N in 10 past forecasts were within 10%"),
  never a single number presented as certain.

---

## 3. Market supply (arrivals): Random Forest (`ai_engine/demand_prediction/`)

**Question it answers:** *"Will more or less produce than usual reach the mandis next week?"* More supply usually
pushes prices down. This is the "demand" part of the original project, measured with real arrival quantities.
Arrivals are available for tomato and onion in the app states. Potato arrivals are not reported there.

**Target.** Arrivals per reporting mandi in the target week ÷ the normal level (average of the last 52 weeks):
- below 0.8 → **LOW**;
- 0.8–1.2 → **NORMAL** (stored as MEDIUM);
- above 1.2 → **HIGH**.

A regressor also estimates the tonnes.

**Features.**
- Arrivals now, over 4 weeks and over 12 weeks, each relative to normal; the 4-week trend.
- The target week's season (week of year, month).
- Arrivals in the same week last year and two years ago.
- The **gap** between the newest arrivals data and the target week (1–26 weeks).

The gap matters because arrival data often arrives late. The model is trained and tested at each gap, so it knows
how much the old data can still tell.

**Accuracy on the test years (2023 → Jul 2026)**, compared with two simple guesses:

| Gap between data and target week | Model | "Same as now" | "Same as last year" |
|---|---:|---:|---:|
| 1 week | **67.7%** | 66.9% | 47.2% |
| 2 weeks | **65.0%** | 63.8% | 47.5% |
| 4 weeks | **61.0%** | 59.4% | 47.6% |
| 8 weeks | **54.2%** | 52.2% | 47.4% |
| 13 weeks | **52.5%** | 48.7% | 46.3% |
| 26 weeks | **49.4%** | 42.4% | 48.0% |

Overall: accuracy 57.5%, macro F1 0.55. The estimated tonnes are off by 19.6% (median), against 21.5% for
"same as now". The confusion matrix is in Admin → Model Accuracy.

**What this means, honestly.**
- With fresh data, the supply level is right about **2 times in 3**. That is only a little better than assuming
  "same as now".
- With old data, the model holds up better than that guess, but accuracy falls towards 50%.
- Therefore:
  - the selling advice uses the supply level **only when the arrivals data is at most 8 weeks old**;
  - the app always shows how old the data is and the tested accuracy for that gap.
- The included arrivals data ends in **July 2026**. Until newer arrivals are imported, the supply page shows the
  outlook with an "old data" warning, and the advice does not use it.

---

## 4. Leaf health check: MobileNetV2 (`ai_engine/crop_detection/`)

**Question it answers:** *"Is this tomato / potato / maize leaf healthy, and if not, which disease does it look like?"*

**Pipeline** (`train.py`):
1. PlantVillage photos are split per class into **70% train / 15% validation / 15% test**
   (10,481 / 2,247 / 2,247 photos; at most 1,000 per class, so large classes do not dominate).
2. Photos are resized to 224×224. Training photos are augmented: flip, rotation, zoom, contrast.
3. MobileNetV2 with ImageNet weights (frozen) + a new softmax head for the 17 classes. The head is trained first,
   with class weights. Then the last 30 layers are fine-tuned with a small learning rate.
4. Evaluation on the untouched test split. The model is exported to **ONNX** (`models/crop_model.onnx`), so the
   website runs it with **onnxruntime**: no TensorFlow needed, and fast on any laptop.

**Accuracy on the test photos (2,247):**
- accuracy **89.5%**
- precision 90.0%
- recall 89.3%
- F1 88.9% (macro)

| Strong (F1 ≥ 0.94) | Weaker (F1 < 0.82) |
|---|---|
| Maize healthy (1.00), Maize common rust (0.99), Potato early blight (0.98), Tomato yellow leaf curl virus (0.97), Potato late blight (0.95) | Tomato mosaic virus (0.77, often missed), Tomato early blight (0.78), Maize grey leaf spot (0.80) |

**Safety in the app.**
- If the model is less than **60% sure**, or the photo is not one of the supported leaves, the app says
  *"Photo is not clear enough"* and does not guess.
- The two next-most-likely answers are shown.
- Every result says *"AI-assisted leaf check. Not a replacement for an agricultural expert."* and points to the
  local Krishi Vigyan Kendra / Kisan Call Centre.

**Limit.** PlantVillage photos show single leaves on a plain background. Photos taken in the field, with soil,
other leaves and shadows, will be less accurate than the test numbers above. The app asks farmers to photograph
one leaf, close up, filling most of the photo.

---

## 5. "Should I sell now?" (`ai_engine/decision_engine/selling_advisor.py`)

The advisor combines the model outputs with simple, explainable rules. It is not a fourth black box.

1. **Price.** For each forecast week the crop may realistically wait (tomato, banana, mango: 1 week;
   onion, potato: up to 4; grains and spices: 4), it computes *expected price change − storage loss*.
   Storage loss is per crop: about 6% a week for tomato, 1.5% for onion, 0.3% for rice.
   A gain of 4% or more favours waiting. An expected fall of 3% or more next week favours selling now.
2. **Supply.** HIGH arrivals favour selling now; LOW arrivals favour waiting. Used only when the data is fresh
   (see section 3).
3. **Weather.** Heavy rain in the next 3 days favours selling now, more strongly for perishables. If the live
   forecast cannot be reached, the advice says so.
4. **Crop condition and freshness.** Diseased or damaged produce, or perishables harvested more than 4 days ago,
   favour selling soon.
5. **Farmer's own price.** If the asking price is more than 25% above the mandi price, or more than 10% below it,
   the advice says so. This is information only; it does not change the decision.

Result: a score above +1.5 means **WAIT 1/2/4 WEEKS**, a score below −1 means **SELL NOW**, and mixed signals give
**CONSIDER AUCTION**, where buyers compete. Large healthy lots that should be sold now also get an auction tip. It comes with the reasons in plain language,
the expected price, and a confidence that comes from the price model's tested reliability.

---

## 6. Product suggestions for buyers (`ai_engine/recommendation/recommend.py`)

Each product becomes a vector: category, crop and location (one-hot), quality score and normalised price.
A buyer's profile is the weighted average of the products they bought (×3) and viewed (×1). Suggestions are ranked
by cosine similarity. New buyers see the best-quality, lowest-price listings.

---

## 7. Retraining and updating

| Task | Command | Time |
|---|---|---|
| Rebuild the price/weather datasets from the pinned sources | `python datasets/build_datasets.py` | 1–10 min (downloads cached in `datasets/raw/`) |
| Retrain the price + supply models | `python ai_engine/train_all.py` | about 1 minute |
| Download leaf photos | `python datasets/download_plantvillage.py` | a few minutes (≈ 1 GB) |
| Retrain the leaf model | `pip install -r requirements-dl.txt` then `python ai_engine/crop_detection/train.py` | 30–90 min on a laptop CPU |
| Add newer mandi prices (no retraining needed) | Admin → Market Data, or `python datasets/update_prices.py` | seconds |

- **Model files.**
  - `ai_engine/price_prediction/model.pkl`: the XGBoost model in XGBoost's portable format, plus its reliability
    tables.
  - `ai_engine/demand_prediction/model.pkl`: the Random Forest models.
  - `models/crop_model.onnx` + `models/crop_labels.json`: the leaf model.
- On start-up, the app checks that the saved models load with the installed library versions. If they do not
  (for example, a different scikit-learn version), it retrains the price and supply models automatically from
  `datasets/`. This takes about 1–3 minutes, once.
- Versions and metrics are stored in `ai_engine/model_metadata.json` and copied into the `model_metadata` table
  on every start.
