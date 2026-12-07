-- =============================================================
--  AGRI SHOP - Intelligent Agricultural Marketplace
--  DATABASE SCHEMA (MySQL 8)
--  Generated: 2026-12-07 14:59
-- =============================================================

-- Creates the agri_shop database and its 25 tables with keys, relationships, indexes and rules.
-- WARNING: running it again DELETES the existing agri_shop tables and their data.
-- You do not need this file if you let the app create the tables (python backend/app.py).

CREATE DATABASE IF NOT EXISTS agri_shop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE agri_shop;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `delivery_tracking`;
DROP TABLE IF EXISTS `auction_bids`;
DROP TABLE IF EXISTS `reviews`;
DROP TABLE IF EXISTS `product_views`;
DROP TABLE IF EXISTS `price_predictions`;
DROP TABLE IF EXISTS `payments`;
DROP TABLE IF EXISTS `order_items`;
DROP TABLE IF EXISTS `demand_predictions`;
DROP TABLE IF EXISTS `deliveries`;
DROP TABLE IF EXISTS `crop_analysis`;
DROP TABLE IF EXISTS `cart_items`;
DROP TABLE IF EXISTS `auctions`;
DROP TABLE IF EXISTS `ai_recommendations`;
DROP TABLE IF EXISTS `products`;
DROP TABLE IF EXISTS `orders`;
DROP TABLE IF EXISTS `notifications`;
DROP TABLE IF EXISTS `farmers`;
DROP TABLE IF EXISTS `customers`;
DROP TABLE IF EXISTS `admins`;
DROP TABLE IF EXISTS `weather_data`;
DROP TABLE IF EXISTS `users`;
DROP TABLE IF EXISTS `settings`;
DROP TABLE IF EXISTS `model_metadata`;
DROP TABLE IF EXISTS `market_prices`;
DROP TABLE IF EXISTS `categories`;

CREATE TABLE categories (
	category_id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(60) NOT NULL, 
	description VARCHAR(255), 
	icon VARCHAR(10), 
	created_at DATETIME, 
	PRIMARY KEY (category_id), 
	UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE market_prices (
	market_price_id INTEGER NOT NULL AUTO_INCREMENT, 
	crop VARCHAR(50) NOT NULL, 
	market VARCHAR(80) NOT NULL, 
	district VARCHAR(80), 
	location VARCHAR(60) NOT NULL, 
	price DOUBLE NOT NULL, 
	arrivals_tonnes DOUBLE, 
	n_markets INTEGER, 
	date DATE NOT NULL, 
	source VARCHAR(60), 
	PRIMARY KEY (market_price_id), 
	CONSTRAINT uq_market_crop_mkt_loc_date UNIQUE (crop, market, location, date), 
	CONSTRAINT ck_market_price_positive CHECK (price > 0), 
	CONSTRAINT ck_market_arrivals_nonneg CHECK (arrivals_tonnes IS NULL OR arrivals_tonnes >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_market_crop_loc_date ON market_prices (crop, location, date);
CREATE INDEX ix_market_crop_market_date ON market_prices (crop, market, date);

CREATE TABLE model_metadata (
	model_id INTEGER NOT NULL AUTO_INCREMENT, 
	model_key VARCHAR(40), 
	model_name VARCHAR(100), 
	model_version VARCHAR(80), 
	training_date DATE, 
	accuracy DOUBLE, 
	metrics_json TEXT, 
	dataset_version VARCHAR(150), 
	PRIMARY KEY (model_id), 
	UNIQUE (model_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE settings (
	setting_key VARCHAR(60) NOT NULL, 
	setting_value VARCHAR(255), 
	description VARCHAR(255), 
	PRIMARY KEY (setting_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE users (
	user_id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(120) NOT NULL, 
	phone VARCHAR(15), 
	password_hash VARCHAR(255) NOT NULL, 
	`role` VARCHAR(20) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (user_id), 
	CONSTRAINT ck_user_role CHECK (role IN ('admin','farmer','customer')), 
	CONSTRAINT ck_user_status CHECK (status IN ('active','pending','suspended'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_role ON users (`role`);

CREATE TABLE weather_data (
	weather_id INTEGER NOT NULL AUTO_INCREMENT, 
	location VARCHAR(60) NOT NULL, 
	date DATE NOT NULL, 
	temperature DOUBLE, 
	humidity DOUBLE, 
	rainfall_mm DOUBLE, 
	rain_probability DOUBLE, 
	weather_condition VARCHAR(40), 
	source VARCHAR(40), 
	PRIMARY KEY (weather_id), 
	CONSTRAINT uq_weather_loc_date UNIQUE (location, date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_weather_data_location ON weather_data (location);

CREATE TABLE admins (
	admin_id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	designation VARCHAR(80), 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (admin_id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE customers (
	customer_id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	customer_type VARCHAR(20), 
	business_name VARCHAR(120), 
	address VARCHAR(255), 
	village VARCHAR(80), 
	district VARCHAR(80), 
	state VARCHAR(60), 
	pincode VARCHAR(10), 
	latitude DOUBLE, 
	longitude DOUBLE, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (customer_id), 
	CONSTRAINT ck_customer_type CHECK (customer_type IN ('individual','retailer','wholesaler')), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE farmers (
	farmer_id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	farm_name VARCHAR(120), 
	village VARCHAR(80), 
	district VARCHAR(80), 
	state VARCHAR(60), 
	pincode VARCHAR(10), 
	farm_size_acres DOUBLE, 
	main_crops VARCHAR(200), 
	latitude DOUBLE, 
	longitude DOUBLE, 
	bio TEXT, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (farmer_id), 
	CONSTRAINT ck_farm_size CHECK (farm_size_acres IS NULL OR farm_size_acres >= 0), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE notifications (
	notification_id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER, 
	type VARCHAR(30), 
	title VARCHAR(120), 
	message VARCHAR(500), 
	link VARCHAR(255), 
	is_read BOOL, 
	created_at DATETIME, 
	PRIMARY KEY (notification_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE TABLE orders (
	order_id INTEGER NOT NULL AUTO_INCREMENT, 
	order_number VARCHAR(20) NOT NULL, 
	checkout_ref VARCHAR(20), 
	customer_id INTEGER NOT NULL, 
	farmer_id INTEGER NOT NULL, 
	status VARCHAR(20), 
	subtotal DOUBLE NOT NULL, 
	delivery_charge DOUBLE, 
	total DOUBLE NOT NULL, 
	payment_method VARCHAR(20), 
	payment_status VARCHAR(20), 
	ship_name VARCHAR(100), 
	ship_phone VARCHAR(15), 
	ship_address VARCHAR(255), 
	ship_village VARCHAR(80), 
	ship_district VARCHAR(80), 
	ship_state VARCHAR(60), 
	ship_pincode VARCHAR(10), 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (order_id), 
	CONSTRAINT ck_order_status CHECK (status IN ('PLACED','CONFIRMED','PACKED','PICKED_UP','IN_TRANSIT','DELIVERED','REJECTED','CANCELLED')), 
	CONSTRAINT ck_order_pay_status CHECK (payment_status IN ('PENDING','PAID','FAILED','REFUNDED')), 
	CONSTRAINT ck_order_amounts CHECK (subtotal >= 0 AND total >= 0 AND delivery_charge >= 0), 
	UNIQUE (order_number), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id), 
	FOREIGN KEY(farmer_id) REFERENCES farmers (farmer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_orders_status ON orders (status);
CREATE INDEX ix_orders_farmer_id ON orders (farmer_id);
CREATE INDEX ix_orders_checkout_ref ON orders (checkout_ref);
CREATE INDEX ix_orders_customer_id ON orders (customer_id);

CREATE TABLE products (
	product_id INTEGER NOT NULL AUTO_INCREMENT, 
	farmer_id INTEGER NOT NULL, 
	category_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	crop VARCHAR(50) NOT NULL, 
	description TEXT, 
	quantity DOUBLE NOT NULL, 
	unit VARCHAR(10), 
	quality VARCHAR(20), 
	harvest_date DATE, 
	location VARCHAR(120), 
	state VARCHAR(60), 
	expected_price DOUBLE NOT NULL, 
	image VARCHAR(255), 
	status VARCHAR(20), 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (product_id), 
	CONSTRAINT ck_product_qty_nonneg CHECK (quantity >= 0), 
	CONSTRAINT ck_product_price_positive CHECK (expected_price > 0), 
	CONSTRAINT ck_product_quality CHECK (quality IN ('A','B','C','Organic')), 
	CONSTRAINT ck_product_status CHECK (status IN ('DRAFT','ACTIVE','SOLD_OUT','INACTIVE')), 
	FOREIGN KEY(farmer_id) REFERENCES farmers (farmer_id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES categories (category_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_products_status ON products (status);
CREATE INDEX ix_products_category_id ON products (category_id);
CREATE INDEX ix_products_name ON products (name);
CREATE INDEX ix_products_crop ON products (crop);
CREATE INDEX ix_products_farmer_id ON products (farmer_id);

CREATE TABLE ai_recommendations (
	recommendation_id INTEGER NOT NULL AUTO_INCREMENT, 
	farmer_id INTEGER, 
	product_id INTEGER, 
	crop VARCHAR(50), 
	location VARCHAR(50), 
	current_price DOUBLE, 
	predicted_price DOUBLE, 
	demand_level VARCHAR(10), 
	weather_risk VARCHAR(10), 
	crop_condition VARCHAR(60), 
	recommendation VARCHAR(40), 
	confidence DOUBLE, 
	reasons TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (recommendation_id), 
	FOREIGN KEY(farmer_id) REFERENCES farmers (farmer_id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_ai_recommendations_farmer_id ON ai_recommendations (farmer_id);

CREATE TABLE auctions (
	auction_id INTEGER NOT NULL AUTO_INCREMENT, 
	farmer_id INTEGER, 
	product_id INTEGER, 
	crop_name VARCHAR(100) NOT NULL, 
	quantity_kg DOUBLE NOT NULL, 
	quality VARCHAR(20), 
	starting_price DOUBLE NOT NULL, 
	min_increment DOUBLE, 
	current_price DOUBLE, 
	start_time DATETIME NOT NULL, 
	end_time DATETIME NOT NULL, 
	status VARCHAR(20), 
	winner_customer_id INTEGER, 
	is_demo BOOL, 
	created_at DATETIME, 
	PRIMARY KEY (auction_id), 
	CONSTRAINT ck_auction_values CHECK (quantity_kg > 0 AND starting_price > 0 AND min_increment > 0), 
	CONSTRAINT ck_auction_times CHECK (end_time > start_time), 
	CONSTRAINT ck_auction_status CHECK (status IN ('SCHEDULED','LIVE','CLOSED')), 
	FOREIGN KEY(farmer_id) REFERENCES farmers (farmer_id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE SET NULL, 
	FOREIGN KEY(winner_customer_id) REFERENCES customers (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_auctions_farmer_id ON auctions (farmer_id);
CREATE INDEX ix_auctions_end_time ON auctions (end_time);
CREATE INDEX ix_auctions_status ON auctions (status);

CREATE TABLE cart_items (
	cart_item_id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id INTEGER, 
	product_id INTEGER, 
	quantity DOUBLE NOT NULL, 
	added_at DATETIME, 
	PRIMARY KEY (cart_item_id), 
	CONSTRAINT uq_cart_customer_product UNIQUE (customer_id, product_id), 
	CONSTRAINT ck_cart_qty_positive CHECK (quantity > 0), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_cart_items_customer_id ON cart_items (customer_id);

CREATE TABLE crop_analysis (
	analysis_id INTEGER NOT NULL AUTO_INCREMENT, 
	farmer_id INTEGER, 
	product_id INTEGER, 
	image_path VARCHAR(255), 
	crop_name VARCHAR(50), 
	crop_condition VARCHAR(60), 
	status VARCHAR(30), 
	confidence DOUBLE, 
	model_version VARCHAR(80), 
	created_at DATETIME, 
	PRIMARY KEY (analysis_id), 
	FOREIGN KEY(farmer_id) REFERENCES farmers (farmer_id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_crop_analysis_farmer_id ON crop_analysis (farmer_id);

CREATE TABLE deliveries (
	delivery_id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER, 
	status VARCHAR(30), 
	pickup_location VARCHAR(150), 
	pickup_lat DOUBLE, 
	pickup_lng DOUBLE, 
	hub_name VARCHAR(100), 
	hub_lat DOUBLE, 
	hub_lng DOUBLE, 
	drop_location VARCHAR(150), 
	drop_lat DOUBLE, 
	drop_lng DOUBLE, 
	vehicle VARCHAR(50), 
	driver_name VARCHAR(80), 
	driver_phone VARCHAR(15), 
	distance_km DOUBLE, 
	eta DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (delivery_id), 
	UNIQUE (order_id), 
	FOREIGN KEY(order_id) REFERENCES orders (order_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_deliveries_status ON deliveries (status);

CREATE TABLE demand_predictions (
	prediction_id INTEGER NOT NULL AUTO_INCREMENT, 
	product_id INTEGER, 
	crop VARCHAR(50) NOT NULL, 
	location VARCHAR(60), 
	expected_quantity DOUBLE, 
	demand_level VARCHAR(10), 
	confidence DOUBLE, 
	details_json TEXT, 
	prediction_date DATETIME, 
	model_version VARCHAR(80), 
	PRIMARY KEY (prediction_id), 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE order_items (
	order_item_id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER, 
	product_id INTEGER, 
	product_name VARCHAR(100), 
	quantity DOUBLE NOT NULL, 
	price_per_kg DOUBLE NOT NULL, 
	line_total DOUBLE NOT NULL, 
	PRIMARY KEY (order_item_id), 
	CONSTRAINT ck_order_item_values CHECK (quantity > 0 AND price_per_kg >= 0), 
	FOREIGN KEY(order_id) REFERENCES orders (order_id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_order_items_order_id ON order_items (order_id);

CREATE TABLE payments (
	payment_id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER, 
	method VARCHAR(20), 
	amount DOUBLE NOT NULL, 
	status VARCHAR(20), 
	transaction_ref VARCHAR(40), 
	gateway VARCHAR(30), 
	created_at DATETIME, 
	PRIMARY KEY (payment_id), 
	CONSTRAINT ck_payment_amount CHECK (amount >= 0), 
	CONSTRAINT ck_payment_status CHECK (status IN ('PENDING','SUCCESS','FAILED')), 
	FOREIGN KEY(order_id) REFERENCES orders (order_id) ON DELETE CASCADE, 
	UNIQUE (transaction_ref)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_payments_order_id ON payments (order_id);

CREATE TABLE price_predictions (
	prediction_id INTEGER NOT NULL AUTO_INCREMENT, 
	product_id INTEGER, 
	crop VARCHAR(50) NOT NULL, 
	location VARCHAR(60), 
	current_price DOUBLE, 
	predicted_7_days DOUBLE, 
	predicted_15_days DOUBLE, 
	predicted_30_days DOUBLE, 
	confidence DOUBLE, 
	farmer_price DOUBLE, 
	price_date DATE, 
	details_json TEXT, 
	prediction_date DATETIME, 
	model_version VARCHAR(80), 
	PRIMARY KEY (prediction_id), 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_price_predictions_product_id ON price_predictions (product_id);

CREATE TABLE product_views (
	view_id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id INTEGER, 
	product_id INTEGER, 
	viewed_at DATETIME, 
	PRIMARY KEY (view_id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_product_views_customer_id ON product_views (customer_id);
CREATE INDEX ix_product_views_product_id ON product_views (product_id);

CREATE TABLE reviews (
	review_id INTEGER NOT NULL AUTO_INCREMENT, 
	product_id INTEGER, 
	customer_id INTEGER, 
	rating INTEGER NOT NULL, 
	comment TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (review_id), 
	CONSTRAINT uq_review_product_customer UNIQUE (product_id, customer_id), 
	CONSTRAINT ck_review_rating CHECK (rating BETWEEN 1 AND 5), 
	FOREIGN KEY(product_id) REFERENCES products (product_id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_reviews_product_id ON reviews (product_id);

CREATE TABLE auction_bids (
	bid_id INTEGER NOT NULL AUTO_INCREMENT, 
	auction_id INTEGER, 
	customer_id INTEGER, 
	amount DOUBLE NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (bid_id), 
	CONSTRAINT ck_bid_amount CHECK (amount > 0), 
	FOREIGN KEY(auction_id) REFERENCES auctions (auction_id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_auction_bids_auction_id ON auction_bids (auction_id);

CREATE TABLE delivery_tracking (
	tracking_id INTEGER NOT NULL AUTO_INCREMENT, 
	delivery_id INTEGER, 
	status VARCHAR(30) NOT NULL, 
	location VARCHAR(150), 
	note VARCHAR(255), 
	created_at DATETIME, 
	PRIMARY KEY (tracking_id), 
	FOREIGN KEY(delivery_id) REFERENCES deliveries (delivery_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_delivery_tracking_delivery_id ON delivery_tracking (delivery_id);

SET FOREIGN_KEY_CHECKS = 1;
