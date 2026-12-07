# Database guide: MySQL + MySQL Workbench, step by step

This guide assumes you have **never used MySQL before**. Follow the parts in order. It takes about 20–30 minutes.

**What are these programs?**
- **MySQL Server** is the database. It runs quietly in the background and stores everything: users,
  produce listings, orders, auctions, and about 69,000 real mandi price records.
- **MySQL Workbench** is a window where *you* can look inside the database. The app does **not** need
  Workbench to run. You use it to check that things work and to browse the data.
- **Agri Shop** (this project) connects to MySQL with the user name and password you put in the `.env` file.

| Part | What you do |
|---|---|
| [A](#part-a--install-mysql-server-and-mysql-workbench) | Install MySQL Server and MySQL Workbench |
| [B](#part-b--connect-to-mysql-with-workbench) | Connect to MySQL with Workbench |
| [C](#part-c--recommended-a-separate-mysql-account-for-the-app) | (Recommended) Create a separate MySQL account for the app |
| [D](#part-d--put-the-database-settings-in-env) | Put the database settings in `.env` |
| [E](#part-e--create-the-tables-and-load-the-data) | Create the tables and load the data |
| [F](#part-f--test-everything) | Test the connection and every database operation |
| [G](#part-g--look-at-the-data-in-workbench) | Look at the data in Workbench |
| [H](#part-h--how-the-database-is-designed) | How the database is designed (tables, relationships, rules, indexes) |
| [I](#part-i--keeping-prices-up-to-date-backups-and-resets) | Newer prices, backups and resets |
| [J](#part-j--common-problems) | Common problems |

---

## Part A — Install MySQL Server and MySQL Workbench

Use **MySQL 8.4 LTS** (the long-term-support version). MySQL 8.0 and 9.x also work.

> **Write down the root password** you choose during installation. You will need it several times.
> "root" is MySQL's main administrator account.

### Windows 10 / 11

1. Open <https://dev.mysql.com/downloads/mysql/>.
   Choose the **8.4 LTS** version, operating system **Microsoft Windows**, and download the
   **Windows (x86, 64-bit), MSI Installer**. On the next page click **"No thanks, just start my download."**
2. Double-click the downloaded `.msi` file. Choose **Typical** and click **Install**.
3. At the end, leave **"Run MySQL Configurator"** ticked and click **Finish**. In the Configurator:
   - **Type and Networking:** keep *Development Computer* and port **3306**. Click **Next**.
   - **Accounts and Roles:** type a **root password** twice (write it down!). Click **Next**.
   - **Windows Service:** keep *"Configure MySQL Server as a Windows Service"* and
     *"Start the MySQL Server at System Startup"* ticked. The service name will be something like
     **MySQL84**. Click **Next**.
   - Keep the defaults on the remaining screens, then click **Execute** and **Finish**.
4. Install **MySQL Workbench**: open <https://dev.mysql.com/downloads/workbench/>, choose **Microsoft Windows**,
   download the `.msi`, and install it with the default options.
   If the installer says **Visual C++ Redistributable** is missing, install it from the link it shows,
   then run the Workbench installer again.

**Check:** press **Win + R**, type `services.msc`, and press Enter. Find **MySQL84** (or MySQL80) in the
list. Its status should be **Running**.

### macOS

1. Open <https://dev.mysql.com/downloads/mysql/>, choose **macOS** and the **8.4 LTS** version, and download
   the **DMG Archive**. Pick **ARM, 64-bit** for Apple M1/M2/M3/M4 Macs, or **x86, 64-bit** for older Intel Macs.
2. Open the `.dmg` file and run the `.pkg` installer. On the **Configuration** step choose
   **"Use Strong Password Encryption"**, type a **root password** (write it down), and keep
   **"Start MySQL Server once the installation is complete"** ticked.
3. Install **MySQL Workbench** from <https://dev.mysql.com/downloads/workbench/>: open the `.dmg` and drag
   **MySQLWorkbench** into **Applications**.

**Check:** open **System Settings → MySQL** (at the bottom of the list). It should say the server is **running**.

(Homebrew alternative: `brew install mysql@8.4`, then `brew services start mysql@8.4`, then
`mysql_secure_installation` to set the root password.)

### Linux (Ubuntu / Debian)

```bash
sudo apt update
sudo apt install mysql-server          # installs and starts MySQL
sudo systemctl status mysql            # should say "active (running)"
sudo snap install mysql-workbench-community     # Workbench (optional on Linux)
```

On Ubuntu, `root` logs in **without a password, and only through `sudo mysql`**. The app cannot use that,
so on Linux you **must** do Part C. Run the script with `sudo mysql < database/create_app_user.sql`
(after changing the password inside it).

---

## Part B — Connect to MySQL with Workbench

1. Open **MySQL Workbench**. The home screen shows **MySQL Connections**.
2. If there is a tile called **Local instance MySQL84** (or similar), click it. If there is no tile:
   click the **⊕** next to *MySQL Connections*, then enter:
   - Connection Name: `Agri Shop`
   - Hostname: `127.0.0.1`   Port: `3306`   Username: `root`

   Click **Test Connection**, type your root password, and click **OK**.
3. Type the root password when asked. Tick **"Save password in vault"** if this is your own computer.
4. A query window opens. On the left is the **Navigator**. Click the **Schemas** tab at its bottom.

> If Workbench shows a **"Connection Warning: Incompatible/nonstandard server version"** message, click
> **Continue Anyway**. It happens when Workbench is older than the server, and it is harmless.

**Check:** type `SELECT VERSION();` in the query window and click the lightning (Execute) button.
You should see a version number such as `8.4.x`.

---

## Part C — (Recommended) A separate MySQL account for the app

The app can log in as `root`, but it is safer to give it **its own account that can only use the
`agri_shop` database**. Then, if someone ever learned the app's password, the rest of your MySQL server
would still be protected.

1. In Workbench, go to **File → Open SQL Script…** and choose `database/create_app_user.sql` from this project.
2. In the line `IDENTIFIED BY 'Change-This-Password-1'`, replace `Change-This-Password-1` with **your own
   password**. Keep the quotes. Use at least 8 characters with letters, a number and a symbol.
3. Click the lightning (Execute) button to run the script. It creates the empty database `agri_shop` and the user `agri_app`,
   and allows `agri_app` to use **only** `agri_shop`.
4. Close the script **without saving**, so your password does not stay in the file.

If you skip this part, use `root` and your root password in Part D.

---

## Part D — Put the database settings in `.env`

The app reads its settings from a file called **`.env`** in the main project folder. This file holds your
passwords, so it is **never uploaded to GitHub**: `.gitignore` blocks it.

1. Make a copy of **`.env.example`** and name the copy **`.env`**.
   - **Windows:** Notepad and Explorer like to name it `.env.txt` by mistake. To avoid that, open
     **Command Prompt** in the project folder and type: `copy .env.example .env`.
     (Or in Explorer turn on **View → Show → File name extensions** and rename the file carefully.)
   - **Mac / Linux:** `cp .env.example .env`
   - `run_windows.bat` and `run_mac_linux.sh` also create `.env` for you the first time.
2. Open `.env` in a text editor (Notepad, TextEdit, VS Code) and fill in:

   ```ini
   DB_USER=agri_app                   # or root, if you skipped Part C
   DB_PASSWORD=YourPasswordHere       # no quotes, no spaces around =
   DB_HOST=localhost
   DB_PORT=3306
   DB_NAME=agri_shop
   ```

   If your password contains a space or a `#`, put it in single quotes: `DB_PASSWORD='my #pass word'`.
3. Change the two secret keys to long random text. These protect logins. To make one, run:
   `python -c "import secrets; print(secrets.token_hex(32))"`
   ```ini
   SECRET_KEY=paste-the-random-text-here
   JWT_SECRET_KEY=paste-another-random-text-here
   ```
4. Save the file.

**Keeping `.env` safe:** never e-mail it, paste it in chats, or upload it. On Mac/Linux you can make it
readable only by you: `chmod 600 .env`. If a password ever leaks, change it in MySQL with
`ALTER USER 'agri_app'@'localhost' IDENTIFIED BY 'new-password';` and then update `.env`.

---

## Part E — Create the tables and load the data

Choose **one** of these ways. **Way 1 is the easiest.**

### Way 1 (easiest): let the app do it

Start the app (`run_windows.bat`, `./run_mac_linux.sh`, or `python backend/app.py`).
On the first start it automatically:
1. creates the database `agri_shop`, if it does not exist yet;
2. creates all **25 tables** with their keys, relationships, rules and indexes;
3. loads the **real data**: 16,514 weekly state prices, 52,429 weekly mandi prices, and 5,325 days of weather;
4. creates the admin account and, with `DEMO_MODE=true`, sample farmers, customers, listings, orders and an auction.

This takes about 10 seconds. On every later start it only checks; it never deletes or reloads your data.

### Way 2: run the SQL files in Workbench

1. **File → Open SQL Script…** → choose `database/schema.sql` → click the lightning (Execute) button.
   This creates the `agri_shop` database and its 25 empty tables.
   Running `schema.sql` again **deletes** all `agri_shop` tables and their data.
2. **File → Run SQL Script…** (*Run*, not *Open*: the file is about 9 MB, too big for the editor) →
   choose `database/seed.sql` → click **Run**. This loads the same real data and sample accounts as Way 1.
3. In the **Schemas** panel, right-click → **Refresh All**. You should see **agri_shop** with 25 tables.

### Way 3: command line

```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
```

---

## Part F — Test everything

In the project folder, run:

```bash
python database/check_connection.py
```

It reads your `.env` file and checks, one step at a time:

```
  [ OK ] .env file found
  [ .. ] MySQL settings from .env: user=agri_app  host=localhost  port=3306  database=agri_shop  password=(set)
  [ OK ] Connected to the MySQL server (version 8.4.x) as 'agri_app'
  [ OK ] Database 'agri_shop' exists
  [ OK ] All 25 tables are present
  [ OK ] users: 8   products: 12   orders: 30
  [ OK ] market prices: 16,514 state-average weeks + 52,429 mandi weeks, newest week 2026-11-30
  [ OK ] weather: 5,325 days
  [ .. ] Testing insert / read / join / update / delete and the safety rules (nothing is kept)...
  [ OK ] INSERT and SELECT with JOIN
  [ OK ] UPDATE
  [ OK ] Unique rule: the same e-mail cannot be registered twice
  [ OK ] Relationship rule: a farmer must belong to an existing user
  [ OK ] Check rule: a role must be admin, farmer or customer
  [ OK ] Check rule: a market price must be above zero
  [ OK ] DELETE

  All checks passed. Start the app with:  python backend/app.py
```

The test rows are written inside a transaction and then undone, so **your data is never changed**.
If a step fails, the script says what is wrong and how to fix it.
`python database/check_connection.py --create` also creates the empty database if it is missing.

**Automatic tests on MySQL.** The tests normally use a temporary SQLite file. To run them on MySQL, use
a separate database whose name ends in `_test`; the tests empty it first:

```bash
# Windows (Command Prompt):  set TEST_DATABASE_URL=mysql+pymysql://root:PASSWORD@localhost:3306/agri_shop_test
export TEST_DATABASE_URL="mysql+pymysql://root:PASSWORD@localhost:3306/agri_shop_test"
python -m pytest tests -v
```

If your password contains special characters, write them with URL codes: `#` → `%23`, `@` → `%40`.

---

## Part G — Look at the data in Workbench

In the **Schemas** panel, open **agri_shop → Tables**. To see a table's contents, right-click it, for example
`market_prices`, and choose **Select Rows – Limit 1000**.

Some useful queries. Paste one into the query window and click the lightning (Execute) button.

```sql
USE agri_shop;

-- Latest weekly tomato prices in Karnataka (Rs per quintal) and how many mandis reported
SELECT date AS week_of, price, n_markets
FROM market_prices
WHERE crop = 'Tomato' AND location = 'Karnataka' AND market = 'All mandis (state average)'
ORDER BY date DESC LIMIT 10;

-- Compare mandis for onion in Maharashtra, latest week
SELECT market, district, price, arrivals_tonnes
FROM market_prices
WHERE crop = 'Onion' AND location = 'Maharashtra' AND market <> 'All mandis (state average)'
  AND date = (SELECT MAX(date) FROM market_prices WHERE crop = 'Onion' AND location = 'Maharashtra')
ORDER BY price DESC;

-- How many accounts of each kind
SELECT role, status, COUNT(*) FROM users GROUP BY role, status;

-- Orders with the buyer's and the farmer's names (JOIN across 5 tables)
SELECT o.order_number, o.status, o.total, cu.name AS customer, fu.name AS farmer
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN users cu    ON cu.user_id    = c.user_id
JOIN farmers f   ON f.farmer_id   = o.farmer_id
JOIN users fu    ON fu.user_id    = f.user_id
ORDER BY o.created_at DESC LIMIT 20;

-- The advice given to farmers
SELECT created_at, crop_name, location, recommendation, confidence
FROM ai_recommendations ORDER BY created_at DESC LIMIT 20;
```

To see a diagram of all tables and their links, go to **Database → Reverse Engineer…**, choose your connection,
then **agri_shop**, then **Next** until **Finish**.

---

## Part H — How the database is designed

Database `agri_shop` uses the `utf8mb4` character set, so Indian-language names and the ₹ sign are stored
correctly. It has 25 tables, all InnoDB (transactions and foreign keys).

| Group | Tables |
|---|---|
| Accounts | `users` (login, role, status) · `farmers` · `customers` · `admins` |
| Catalogue | `categories` · `products` · `reviews` · `product_views` · `cart_items` |
| Market data (real) | `market_prices` (weekly Agmarknet prices) · `weather_data` (NASA POWER daily weather) |
| AI results | `price_predictions` · `demand_predictions` · `ai_recommendations` · `crop_analysis` · `model_metadata` |
| Orders | `orders` · `order_items` · `payments` |
| Auctions | `auctions` · `auction_bids` |
| Deliveries | `deliveries` · `delivery_tracking` |
| System | `notifications` · `settings` |

### Relationships (foreign keys)

```
users ─1:1─ farmers ─1:N─ products ─1:N─ order_items N:1─ orders N:1─ customers ─1:1─ users
  │            │  └─1:N─ auctions ─1:N─ auction_bids N:1─ customers       │
  │            │  └─1:N─ ai_recommendations, crop_analysis               ├─1:1─ deliveries ─1:N─ delivery_tracking
  └─1:1─ admins└─1:N─ orders                                             └─1:N─ payments
users ─1:N─ notifications       categories ─1:N─ products       products ─1:N─ reviews, cart_items, product_views
```

| Child → parent | When the parent is deleted |
|---|---|
| `farmers`, `customers`, `admins`, `notifications` → `users` | deleted too (CASCADE) |
| `products`, `auctions`, `ai_recommendations`, `crop_analysis` → `farmers` | deleted too (CASCADE) |
| `order_items`, `payments`, `deliveries` → `orders`; `delivery_tracking` → `deliveries` | deleted too (CASCADE) |
| `cart_items`, `reviews`, `product_views` → `products` / `customers` | deleted too (CASCADE) |
| `auction_bids` → `auctions` / `customers` | deleted too (CASCADE) |
| `order_items`, `auctions`, `price_predictions`, `demand_predictions`, `ai_recommendations`, `crop_analysis` → `products` | link set to empty (SET NULL), so order history is kept |
| `orders` → `customers` / `farmers`; `products` → `categories` | blocked while child rows exist (orders are never lost) |

### Rules the database itself enforces

| Kind | Examples |
|---|---|
| **Unique** | `users.email` · one farmer/customer/admin row per user · `orders.order_number` · `payments.transaction_ref` · one delivery per order · one cart line per customer + product · one review per customer + product · one price per crop + mandi + state + week · one weather row per state + day |
| **Check** | `users.role` ∈ admin/farmer/customer · `users.status` ∈ active/pending/suspended · `products.expected_price > 0` · `products.quantity ≥ 0` · `products.quality` ∈ A/B/C/Organic · order and payment status lists · money amounts ≥ 0 · `reviews.rating` 1–5 · `auctions.end_time > start_time` · `market_prices.price > 0` · arrivals ≥ 0 |
| **Not null** | names, e-mails, password hashes, prices, quantities, dates |

The app also checks every form before saving, so people see friendly messages. The database rules are
the last line of defence.

### Indexes (fast searches)

`users(email)`, `users(role)` · `products(farmer_id)`, `(status)`, `(crop)`, `(name)`, `(category_id)` ·
`orders(customer_id)`, `(farmer_id)`, `(status)`, `(checkout_ref)` · `market_prices(crop, location, date)` and
`(crop, market, date)` (used by every forecast and price chart) · `weather_data(location)` ·
`auctions(status)`, `(end_time)` · `notifications(user_id)` · and the other foreign-key columns.

### Notes

- **Units:** `products.expected_price` and `market_prices.price` are in **₹ per quintal** (100 kg).
  `products.quantity` is in **kg**. Customers see ₹ per kg. `market_prices.arrivals_tonnes` is tonnes per week.
- `market_prices.date` is the **Monday of the week**. Rows with `market = 'All mandis (state average)'` hold the
  state's weekly price (the median of all reporting mandis) and are what the AI models use. The other rows are
  individual mandis, shown in "Compare mandis".
- Passwords are stored only as salted hashes (werkzeug scrypt/PBKDF2), never as readable text.
- All SQL goes through SQLAlchemy with bound parameters, which protects against SQL injection.
- `schema.sql` and `seed.sql` are generated from the Python models: `python database/export_sql.py`.
  Run it after changing a model, so the files always match the code.

---

## Part I — Keeping prices up to date, backups and resets

**Newer mandi prices.** The forecasts need prices from the last 6 weeks. To add newer prices:
- **Admin → Market Data → Upload a price file:** upload a CSV downloaded from agmarknet.gov.in or
  data.gov.in. The page shows the accepted columns.
- **Or automatically:** get a free API key at <https://data.gov.in>, put it in `.env` as
  `DATA_GOV_IN_API_KEY=...`, and run `python datasets/update_prices.py` (for example once a week).

Both apply the same cleaning as the training data (weekly median per mandi, sanity range, outlier removal)
and then recompute the state averages.

**Backup.** In Workbench, go to **Server → Data Export**, tick `agri_shop`, choose
**Export to Self-Contained File**, and click **Start Export**.
Command line: `mysqldump -u root -p agri_shop > agri_shop_backup.sql`

**Restore.** In Workbench, go to **Server → Data Import → Import from Self-Contained File**.
Command line: `mysql -u root -p agri_shop < agri_shop_backup.sql`

**Start again with fresh sample data** (deletes everything in `agri_shop`): `python backend/seed.py --reset`

**Reload only the market prices and weather from `datasets/`:** `python backend/seed.py --load-market-data`

---

## Part J — Common problems

| Message / problem | What it means and how to fix it |
|---|---|
| `Cannot reach a MySQL server at localhost:3306` | MySQL is not running. **Windows:** Win + R → `services.msc` → **MySQL84** → **Start**. **Mac:** System Settings → MySQL → Start. **Linux:** `sudo systemctl start mysql`. If you chose a different port during installation, put it in `DB_PORT`. |
| `MySQL refused the user name or password` (error 1045) | `DB_USER` / `DB_PASSWORD` in `.env` do not match MySQL. Passwords are case-sensitive. Remove any spaces at the end of the line. Check that the file is really called `.env` and not `.env.txt`. |
| `The database 'agri_shop' does not exist yet` (error 1049) | Run `python database/check_connection.py --create`, start the app (it creates it), or run `CREATE DATABASE agri_shop;` in Workbench. |
| `not allowed to use the database` (error 1044) | The MySQL user has no rights on `agri_shop`. Run `database/create_app_user.sql` as root. |
| `'cryptography' package is required` | Run `pip install cryptography`. MySQL 8 passwords need it. |
| Ubuntu: `Access denied for user 'root'@'localhost'` even with the right password | Ubuntu's root uses `sudo mysql` only. Do Part C and use `agri_app`. |
| Workbench: *"Connection Warning: Incompatible/nonstandard server version"* | Harmless. Click **Continue Anyway**. |
| Workbench freezes when opening `seed.sql` | Use **File → Run SQL Script…** instead of *Open*, or use Way 1 / Way 3. |
| `Duplicate entry ... for key 'users.email'` | That e-mail is already registered. The unique rule is working. |
| Forecast says *"prices were last updated on …"* | That crop/state has no recent prices. Add newer prices (Part I). |
| Want to use the app without MySQL for a quick try | In `.env`, remove the `#` before `DATABASE_URL=sqlite:///agri_shop.db`. The app then uses a single file instead. |
