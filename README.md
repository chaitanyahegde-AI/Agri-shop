# 🌱 AGRI SHOP — Intelligent Agricultural Marketplace

A website where **farmers sell directly to customers, retailers and wholesalers**, with **AI** that tells farmers
the future price, the demand, the crop health and **when to sell**.

(BE CSE project · Python + Flask + MySQL + Machine Learning + Deep Learning)

---

## 📦 What is inside this folder?

| Folder / file | What it is |
|---|---|
| `backend/` | The website (Python Flask). **`backend/app.py` starts everything.** |
| `ai_engine/` | The AI: price prediction (XGBoost), demand prediction (Random Forest), crop image analysis (MobileNetV2), recommendations, selling advisor |
| `database/` | **`schema.sql`** (creates the tables) and **`seed.sql`** (demo data) for MySQL |
| `datasets/` | Data used to train the AI models |
| `models/` | Where the deep learning crop model is saved after training |
| `docs/` | Project documents (HLD, LLD, API, database, ML, DL) |
| `tests/` | Automatic tests |
| `.env` | Settings file — **you put your MySQL password here** |
| `run_windows.bat` / `run_mac_linux.sh` | Double-click start scripts |

---

## ✅ Step 1 — Install these (one time only)

1. **Python 3.10, 3.11 or 3.12** → https://www.python.org/downloads/
   ⚠️ On Windows, tick **"Add Python to PATH"** on the first install screen.
2. **MySQL 8 + MySQL Workbench** → https://dev.mysql.com/downloads/installer/
   Remember the **root password** you choose during installation.

> 💡 No MySQL? You can skip it — see "Easy mode without MySQL" below.

---

## ✅ Step 2 — Create the database (MySQL)

1. Open **MySQL Workbench** → click your local connection → enter your password.
2. Menu **File → Open SQL Script…** → choose `database/schema.sql` → click the ⚡ (lightning) button.
3. Again **File → Open SQL Script…** → choose `database/seed.sql` → click ⚡.
4. Done! A database called `agri_shop` now exists with demo data.

(Command line alternative: `mysql -u root -p < database/schema.sql` then `mysql -u root -p < database/seed.sql`)

> If you forget the `seed.sql` step, the app fills in the demo data by itself the first time it starts.

---

## ✅ Step 3 — Put your MySQL password in the `.env` file

Open the file **`.env`** (in the main folder) with Notepad and change this line:

```
DB_PASSWORD=your_mysql_password_here
```

to your real MySQL password, then save.

---

## ✅ Step 4 — Start the website

**Windows:** double-click **`run_windows.bat`**
**Mac / Linux:** open Terminal in this folder and type `./run_mac_linux.sh`

The first time, it downloads the needed packages (takes 2–5 minutes). When you see

```
AGRI SHOP is running!  Open:  http://localhost:5000
```

open **http://localhost:5000** in Chrome. To stop it, press **CTRL + C** in that window.

<details>
<summary>Manual way (if the script does not work)</summary>

```
python -m venv venv
venv\Scripts\activate            (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python backend/app.py
```
</details>

---

## 🔑 Demo logins

| Role | Email | Password |
|---|---|---|
| Farmer | `farmer1@agrishop.com` | `farmer123` |
| Customer | `customer@agrishop.com` | `customer123` |
| Admin | `admin@agrishop.com` | `admin123` |
| Buyers for auctions | `retailer@agrishop.com`, `wholesaler@agrishop.com` | `customer123` |

(`farmer4@agrishop.com` is a farmer waiting for admin approval — good for showing the approval feature.)

---

## 🎬 Demo flow for your presentation (about 5 minutes)

1. Log in as **Farmer** → see the dashboard with the **AI Market Insight**, weather and price chart.
2. Click **Add Produce** → Tomato, 500 kg, Grade A, Karnataka, ₹2400 per quintal, upload a tomato photo.
3. Click **ANALYZE WITH AI** → the AI report shows crop condition, 7/15/30-day prices, demand and
   **SELL NOW / WAIT / CONSIDER AUCTION** with confidence.
4. Click **LIST PRODUCE IN MARKETPLACE**. Log out.
5. Log in as **Customer** → Marketplace → add the tomato to cart → Checkout → pay with UPI (test mode).
6. Log out → log in as **Farmer** → **Orders** → **Accept** → click **Mark: Packed / Picked Up / In Transit …**
7. Log in as **Customer** → **My Orders → Track** → see the map and delivery timeline.
8. Bonus: **Live Auctions** (open the same auction as farmer and as a buyer in two browsers — bids update live),
   **Admin → AI Analytics** (model accuracy, confusion matrix), **Admin → Farmers → Approve**.

---

## 🟢 Easy mode without MySQL

Open `.env` and remove the `#` in front of this line:

```
DATABASE_URL=sqlite:///agri_shop.db
```

Start the app. It creates a small file database and loads the demo data automatically.
(For the final project demo, MySQL is recommended because the project uses MySQL.)

---

## 🤖 About the AI (say this in viva)

| Feature | Algorithm | File |
|---|---|---|
| Price prediction (7/15/30 days) | **XGBoost Regression** | `ai_engine/price_prediction/` |
| Demand prediction (LOW/MEDIUM/HIGH + kg) | **Random Forest** | `ai_engine/demand_prediction/` |
| Product recommendation | **Content-based filtering** (cosine similarity) | `ai_engine/recommendation/recommend.py` |
| Crop image analysis | **MobileNetV2 transfer learning** | `ai_engine/crop_detection/` |
| Selling recommendation | ML + DL results + business rules | `ai_engine/decision_engine/selling_advisor.py` |

**Be honest about these 2 points:**
- The **market / sales / weather training data is simulated** (realistic Indian patterns, but not real records).
  It is in `datasets/`. You can replace it with real Agmarknet data with the same columns and retrain.
- The **deep learning crop model must be trained by you** (the image dataset is ~1–2 GB, so it is not included).
  Until then, crop analysis runs in a clearly labelled **demo colour-analysis mode** so the website still works.

### Train the deep learning model (optional, for the final demo)
1. Download the **PlantVillage** dataset from Kaggle.
2. Put the class folders inside `datasets/crop_dataset/` (e.g. `Tomato___healthy/`, `Tomato___Early_blight/` …).
3. `pip install -r requirements-dl.txt`
4. `python ai_engine/crop_detection/train.py` (takes 20–60 min on a laptop; Google Colab is faster)
5. Restart the app → crop analysis now uses MobileNetV2 automatically, and metrics appear in Admin → AI Analytics.

### Retrain the ML models
`python ai_engine/train_all.py` (about 30 seconds). The app also does this automatically if the saved models
do not work on your computer.

---

## 🛠️ Common problems

| Problem | Fix |
|---|---|
| `'python' is not recognized` | Re-install Python and tick **Add Python to PATH**. |
| "COULD NOT CONNECT TO THE DATABASE" | MySQL not running, or wrong password in `.env`, or you didn't run `schema.sql`. |
| `Access denied for user 'root'` | Wrong `DB_PASSWORD` in `.env`. |
| Port 5000 already in use | Change `PORT=5000` to `PORT=5050` in `.env`, open http://localhost:5050 |
| Map / weather show "offline" | They need internet. Everything else works offline. |
| Want fresh demo data | `python backend/seed.py --reset` (⚠️ deletes all data) |

Run the automatic tests: `python -m pytest tests -v`

---

## 🔒 Security features
Password hashing · JWT for APIs · role-based access (admin/farmer/customer) · SQLAlchemy (prevents SQL injection) ·
image type + 5 MB size checks · server-side payment signature check · secrets only in `.env` · CORS limited to the app ·
error pages (404/403/500) · logging.

More details: see the `docs/` folder.
