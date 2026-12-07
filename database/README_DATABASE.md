# Agri Shop — Database files (MySQL)

1. Open **MySQL Workbench** and connect to your local server.
2. **File → Open SQL Script → `schema.sql`** → press ⚡ (creates the `agri_shop` database and 25 tables).
3. **File → Open SQL Script → `seed.sql`** → press ⚡ (adds demo farmers, customers, products, prices, orders, auctions).
4. Put your MySQL password in the project's `.env` file (`DB_PASSWORD=...`).

Command line: `mysql -u root -p < schema.sql` then `mysql -u root -p < seed.sql`

Demo logins: admin@agrishop.com / admin123 · farmer1@agrishop.com / farmer123 · customer@agrishop.com / customer123
⚠️ Running `schema.sql` again deletes all tables and data in `agri_shop`.
