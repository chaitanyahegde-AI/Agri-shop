# Database (MySQL)

Files: `database/schema.sql` (tables) and `database/seed.sql` (demo data). Database name: `agri_shop`, charset utf8mb4.
25 tables, primary keys, foreign keys (ON DELETE CASCADE / SET NULL), unique constraints, indexes and timestamps.

| Group | Tables |
|---|---|
| Users | `users` (role, status) · `farmers` · `customers` · `admins` |
| Catalogue | `categories` · `products` · `reviews` · `product_views` · `cart_items` |
| Market data | `market_prices` · `weather_data` |
| AI results | `price_predictions` · `demand_predictions` · `ai_recommendations` · `crop_analysis` · `model_metadata` |
| Orders | `orders` · `order_items` · `payments` |
| Auctions | `auctions` · `auction_bids` |
| Logistics | `deliveries` · `delivery_tracking` |
| System | `notifications` · `settings` |

Notes
- `users` holds login data; `farmers`/`customers`/`admins` hold role details (1-to-1 via `user_id`, unique).
- `products.expected_price` is ₹ per quintal (100 kg); `products.quantity` is always kg. Customers see ₹/kg.
- `crop_analysis.crop_condition` and `ai_recommendations.crop_condition` (the word `condition` is reserved in MySQL).
- One checkout can create several `orders` (one per farmer), linked by `orders.checkout_ref`.
- Passwords are stored as hashes (`werkzeug` PBKDF2/scrypt), never in plain text.

Regenerate the SQL after changing models: `python database/export_sql.py`.
