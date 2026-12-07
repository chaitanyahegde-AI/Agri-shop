-- =============================================================
--  AGRI SHOP - OPTIONAL (recommended): a separate MySQL account for the app
-- =============================================================
--  Why: the app then logs in with an account that can only touch the agri_shop database,
--  not your MySQL root account.
--
--  1. Change  Change-This-Password-1  below to your own password (keep the quotes).
--  2. Run this script while connected as root (MySQL Workbench: open it and press the lightning icon).
--  3. In the project's .env file put:
--         DB_USER=agri_app
--         DB_PASSWORD=the password you chose
--  4. Check:  python database/check_connection.py
-- =============================================================

CREATE DATABASE IF NOT EXISTS agri_shop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'agri_app'@'localhost' IDENTIFIED BY 'Change-This-Password-1';
GRANT ALL PRIVILEGES ON agri_shop.* TO 'agri_app'@'localhost';
FLUSH PRIVILEGES;
