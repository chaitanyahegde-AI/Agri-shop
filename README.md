# Agri Shop — sell directly, sell at the right time

Agri Shop is a website where **farmers sell their produce directly to customers, retailers and wholesalers**,
and get **honest market help**:
- what the mandi price is today;
- where the price is likely to go in the next 1–4 weeks;
- whether more or less produce than usual is reaching the mandis;
- whether a leaf looks diseased;
- a clear answer to **"Should I sell now, wait, or try an auction?"**, with the reasons in simple words.

The market help is built on **real government data** (Agmarknet mandi prices, NASA POWER weather) and
**trained machine-learning models**. Every accuracy number is measured on years of data the models never saw,
and is shown inside the app.

(BE CSE project · Python · Flask · MySQL · XGBoost · Random Forest · MobileNetV2)

![Agri Shop home page](docs/screenshots/home.jpg)

---

## What can people do?

| Farmers | Buyers (customers, retailers, wholesalers) | Admin |
|---|---|---|
| List produce with a photo and price | Browse and search fresh produce by crop, state and quality | Approve new farmers |
| **Should I sell now?** advice in one step | Cart, checkout, UPI / card / cash on delivery (test mode) | See orders, payments, deliveries |
| Today's mandi prices; compare mandis, or see the **nearest mandis to the farm** (any state, with km) | Track orders from farm to door; see **how far** each farm is, sort by **nearest** | **Market Data**: add newer mandi prices (CSV upload) |
| Price forecast for 1, 2 and 4 weeks with a likely range | Bid in live auctions | **Model Accuracy**: test results of every model |
| Market supply outlook (arrivals at mandis) | Product suggestions based on what they buy | Reports and settings, including **delivery charges** |
| Leaf health check from a photo | Reviews | |
| Orders, live auctions, deliveries, earnings | | |

**Crops (52):**
- **Vegetables:** tomato, onion, potato, beans, brinjal, cabbage, cauliflower, carrot, lady finger, capsicum, cucumber,
  beetroot, green chilli, drumstick, gourds, radish, pumpkin, green peas, garlic, sweet potato, leafy greens.
- **Fruits, grains, pulses, spices, oilseeds.**
- **Plantation and commercial crops:** arecanut, coconut, copra, coffee, black pepper, cardamom, cotton, jaggery.
- **Flowers:** marigold, jasmine, rose, chrysanthemum, crossandra, tuberose.

All of them can be listed and bought. **Mandi prices and forecasts exist for 39 of them.** Flowers, leafy greens,
coconut, coffee and cardamom have no reliable mandi prices, and the app says why. The leaf health check covers
tomato, potato and maize leaves only.

**Delivery:** each farmer ships separately. The fee is shown in the cart before paying: ₹49 + ₹2 per 100 kg per km
of road distance from the farm. It is free above ₹1,000 when the farm is within 30 km. The admin can change these
numbers. Nearby orders go straight from the farm to the buyer; longer ones go through the nearest hub on the way.
Buyers track each order on a map.

![Should I sell now? page](docs/screenshots/advice.jpg)

---

## Quick start

You need **Python** and **MySQL**. If you have never used MySQL, follow the illustrated, step-by-step
**[Database guide](docs/DATABASE.md)**. It covers installing MySQL and Workbench on Windows, Mac and Linux,
the `.env` file, and testing.

### Step 1 — Install (one time)

1. **Python 3.11, 3.12 or 3.13** from <https://www.python.org/downloads/>.
   **Note:** On Windows, tick **"Add Python to PATH"** on the first installer screen.
2. **MySQL 8.4 LTS + MySQL Workbench**. See [Database guide → Part A](docs/DATABASE.md#part-a--install-mysql-server-and-mysql-workbench).
   **Write down the root password** you choose.

### Step 2 — Get the project

Download this repository (green **Code** button → **Download ZIP**, then unzip it), or:
```bash
git clone https://github.com/chaitanyahegde-AI/Agri-shop.git
cd Agri-shop
```

### Step 3 — Settings file (`.env`)

Copy `.env.example` to a new file named **`.env`** and type your MySQL password after `DB_PASSWORD=`.
(Windows: in Command Prompt run `copy .env.example .env`. The start script also does this for you.)
For a safer setup with a separate MySQL account, see [Database guide → Part C](docs/DATABASE.md#part-c--recommended-a-separate-mysql-account-for-the-app).

### Step 4 — Start

- **Windows:** double-click **`run_windows.bat`**
- **Mac / Linux:** in Terminal, in the project folder: `./run_mac_linux.sh`

The first time, it installs the Python packages (2–5 minutes). Then it **checks the database connection**,
creates the `agri_shop` database and its 25 tables, and loads the real price and weather data
(about 10 seconds). When you see

```
AGRI SHOP is running!  Open:  http://localhost:5000
```

open **<http://localhost:5000>** in your browser. To stop, press **Ctrl + C** in that window.

<details>
<summary>Manual way (if the scripts do not work)</summary>

```bash
python -m venv venv
venv\Scripts\activate                       # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python database/check_connection.py --create
python backend/app.py
```
</details>

> **No MySQL yet and just want to look around?** In `.env`, remove the `#` in front of
> `DATABASE_URL=sqlite:///agri_shop.db`. The app then uses a single local file instead of MySQL.

---

## Sample prices in demo mode

The real Agmarknet history ends at different weeks for different crops (most crops Aug 2026, arecanut 2021).
With `DEMO_MODE=true`, the app continues each crop's real history up to last week with sample prices, so every
page and forecast works in a demo. These rows are stored with `source = "sample"`, the app shows a
"Demo prices" label, and they are deleted automatically when real prices are imported (Admin → Market Data).


**Photos from the Stitch design:** open `tools/stitch_photos.html` in Chrome (signed in to the Google account used
for Stitch), press Ctrl+S, choose "Webpage, Complete", then run
`venv\Scripts\python tools\import_stitch_photos.py "<folder>\stitch_photos_files"`.


Each crop has a built-in drawing. To show a real photo instead, save it with the crop's name in lowercase,
spaces as `_`, in `backend/static/images/products/`, for example `tomato.jpg`, `black_pepper.jpg`, `lady_finger.jpg`
or `tur_red_gram.jpg`. `.jpg`, `.jpeg`, `.webp` and `.png` all work. The photo is used everywhere straight away,
for every product of that crop (photos a farmer uploads for a product still come first).
For the home page and the login page, add `backend/static/images/site/hero.jpg` (a wide farm photo)
and `backend/static/images/site/login.jpg` (a farmer in a field). Without them, the home page shows a live
mandi price panel and the login page a plain green panel. Use photos you are allowed to use (your own,
or free ones from Pexels, Unsplash or Wikimedia Commons), about 1200 px wide.

## Demo logins (when `DEMO_MODE=true`)

| Role | E-mail | Password |
|---|---|---|
| Farmer | `farmer1@agrishop.com` | `farmer123` |
| Customer | `customer@agrishop.com` | `customer123` |
| Admin | `admin@agrishop.com` | `admin123` |
| Auction buyers | `retailer@agrishop.com`, `wholesaler@agrishop.com` | `customer123` |

`farmer5@agrishop.com` (Puttur, Dakshina Kannada) sells arecanut, coconut and black pepper;
`farmer6@agrishop.com` (Doddaballapur) sells flowers and vegetables.
`farmer4@agrishop.com` is waiting for admin approval, which is useful for showing that feature.
The sample farmers, listings and orders are marked as sample data. The market prices and weather are real.
Set `DEMO_MODE=false` for real use, and change the admin password under **Admin → Settings**.

### A 5-minute walkthrough

1. Log in as the **Farmer**. **Home** shows the advice for your latest produce, the weather, and the tomato
   price trend.
2. **Should I sell now?** Choose Tomato and Karnataka, type your price (for example ₹1,800 per quintal), and
   press **Get advice**. You see SELL NOW / WAIT / CONSIDER AUCTION, the reasons, the price forecast with its
   likely range, and how reliable it has been.
3. **My Produce → Add Produce**: Tomato, 500 kg, your price, a photo. Press **Save and get selling advice** to
   open the produce report, then press **List in marketplace**.
4. **Leaf Health Check**: try one of the example leaves, or upload a photo of a tomato, potato or maize leaf.
5. Log in as the **Customer**: **Buy Produce** → add the tomato to the cart → Checkout → pay with UPI (test mode).
6. As the **Farmer**: **Orders** → **Accept** → **Mark: Packed / Picked Up / In Transit …**
   As the **Customer**: **My Orders → Track** shows the delivery timeline and map.
7. **Auctions**: open the live auction as the farmer and as a buyer in two browsers. Bids update instantly.
8. As the **Admin**: **Model Accuracy** shows every model's test results; **Market Data** shows how fresh the
   prices are and lets you add newer ones.

---

## The data and the AI (in short)

| Feature | Model | Data | Tested accuracy (on 2023–2026 data the model never saw) |
|---|---|---|---|
| Price forecast (1, 2, 4 weeks) | XGBoost | Agmarknet weekly mandi prices 2002–2026 + NASA POWER weather | 4 weeks ahead: price direction right **69.0%** of the time; error **15.1% smaller** than assuming "no change". 1 week: average error 13.6%. |
| Market supply (arrivals) | Random Forest | Agmarknet weekly mandi arrivals (tomato, onion, potato) | **67.7%** correct (LOW / NORMAL / HIGH) one week ahead; falls with older data |
| Leaf health check | MobileNetV2 (transfer learning, ONNX) | PlantVillage leaf photos, 17 classes | **89.5%** accuracy, F1 0.89 on 2,247 test photos |
| Should I sell now? | Explainable rules that combine the above + weather + storage loss | – | – |
| Buyer suggestions | Content-based filtering | the marketplace's own orders and views | – |

**What the app does to stay honest:**
- Forecasts are only made when the crop's mandi prices are **less than 6 weeks old**. Otherwise the farmer is
  told the date of the last price, and nothing is guessed.
- Prices always come with a **likely range**, plus a note such as "in past tests, the 1-week forecast was within
  10% of the real price 42 times out of 100".
- The supply outlook shows how old its data is. The advice only uses it when the data is fresh.
- Unclear leaf photos (below 60% confidence) are not guessed.

With the included data (newest week **30 Nov 2026**), forecasts work for **Tomato, Onion and Potato in all 5
states**. Other crops need newer prices first: see below. Arecanut prices are kept only for the main traded grades
(Rashi, Chali…). The newest such public records are from 2021, so arecanut has no forecast until newer prices are added.

Full details on the data sources, cleaning, features, training, metrics and limits are in
**[docs/ML.md](docs/ML.md)**.

### Keeping prices up to date

Mandi prices change every day, so add new prices regularly (for example once a week):
- **Admin → Market Data → Upload a price file**: a CSV downloaded from agmarknet.gov.in or data.gov.in; or
- **automatically**: put a free data.gov.in API key in `.env` (`DATA_GOV_IN_API_KEY=...`) and run
  `python datasets/update_prices.py`.

The models do not need retraining for this. They always read the newest prices from the database.

### Retraining

```bash
python datasets/build_datasets.py     # rebuild the datasets from the pinned public sources
python ai_engine/train_all.py         # retrain the price + supply models (about 1 minute)
python ai_engine/crop_detection/train.py   # retrain the leaf model (see docs/DL.md)
```

---

## What is inside this folder?

| Folder / file | What it is |
|---|---|
| `backend/` | The website (Flask). **`backend/app.py` starts everything.** Routes, templates, CSS/JS, services |
| `ai_engine/` | The models: `price_prediction/`, `demand_prediction/` (market supply), `crop_detection/`, `decision_engine/`, `recommendation/` |
| `models/` | The trained leaf model (`crop_model.onnx`) and its class names |
| `datasets/` | The real datasets, the scripts that build them, and the price updater. See [datasets/README.md](datasets/README.md) |
| `database/` | `check_connection.py`, `create_app_user.sql`, `schema.sql`, `seed.sql`. See [database/README_DATABASE.md](database/README_DATABASE.md) |
| `docs/` | [DATABASE](docs/DATABASE.md) · [ML](docs/ML.md) · [DL](docs/DL.md) · [API](docs/API.md) · [HLD](docs/HLD.md) · [LLD](docs/LLD.md) · [SETUP](docs/SETUP.md) |
| `tests/` | Automatic tests (pages, security, APIs, real model predictions, full order flow) |
| `.env.example` | Template for your settings. Your real `.env` is never uploaded |
| `run_windows.bat` / `run_mac_linux.sh` | One-click start scripts |

---

## Tests

```bash
python -m pytest tests -v
```

These 10 tests cover:
- every page for every role, and access control;
- the REST APIs;
- that forecasts come from the stored data;
- the advice rules;
- the leaf model on real example leaves;
- the price-file import;
- the admin password change;
- the full order flow (list → buy → pay → deliver) and a live auction bid.

They use a temporary SQLite file. To run them on MySQL, see [docs/DATABASE.md → Part F](docs/DATABASE.md#part-f--test-everything).

---

## Common problems

| Problem | Fix |
|---|---|
| `'python' is not recognized` | Re-install Python and tick **Add Python to PATH**. |
| "COULD NOT CONNECT TO THE DATABASE" | The message tells you the cause. Run `python database/check_connection.py` for a step-by-step check. Details: [docs/DATABASE.md → Part J](docs/DATABASE.md#part-j--common-problems). |
| `Access denied for user` | The password in `.env` does not match MySQL. Make sure the file is `.env`, not `.env.txt`. |
| Port 5000 already in use | In `.env`, set `PORT=5050`, then open <http://localhost:5050>. |
| "Prices for … were last updated on …" | That crop has no recent mandi prices. Add newer prices (Admin → Market Data). |
| Weather says the live forecast could not be reached | The live forecast needs internet. The app shows the last recorded day instead. |
| Start again with fresh sample data | `python backend/seed.py --reset` (deletes all data) |

---

## Security

- Passwords are stored only as salted hashes.
- Sessions are used for pages and JWTs for the REST API, with role-based access (admin / farmer / customer).
- SQLAlchemy uses bound parameters, so there is no SQL injection.
- Image uploads are checked for type and limited to 5 MB.
- The payment signature is checked on the server.
- Secrets live only in `.env`, which git ignores.
- The app can use a dedicated MySQL account that can only reach `agri_shop`.
- CORS is limited to the app's own address.
- Friendly error pages (404/403/413/500) are shown, and errors are logged.

---

## Architecture

High-level and low-level design, with flow, sequence, state and ER diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
Slide-ready PNGs are in [docs/architecture/](docs/architecture/).

## Credits and data sources

- **Mandi prices and arrivals:** Agmarknet, Directorate of Marketing & Inspection, Government of India (via data.gov.in).
- **Weather:** NASA POWER (power.larc.nasa.gov) and Open-Meteo (live forecast).
- **Leaf photos:** PlantVillage, Hughes & Salathé (2015).
- **Places (for distances):** GeoNames (geonames.org, CC BY 4.0) via the cities.json project; Census 2011 district
  boundaries from DataMeet India (MIT licence).
- **Crop photos:** Wikimedia Commons contributors (CC BY, CC BY-SA and public domain). The photographer and licence
  of every photo are listed in [docs/PHOTO_CREDITS.txt](docs/PHOTO_CREDITS.txt).
- **Font:** Inter by Rasmus Andersson (SIL Open Font License, stored in `backend/static/vendor/inter`).
- Help for farmers: **Kisan Call Centre 1800-180-1551** (free) · your local Krishi Vigyan Kendra (KVK).

The AI gives guidance, not guarantees. Market prices can change quickly. Farmers should also check with their
local mandi and agriculture officer.
