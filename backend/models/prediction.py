"""Market data, weather data and all AI result tables."""
from extensions import db
from models.base import Serializer, now


STATE_MARKET = "All mandis (state average)"   # market name used for the weekly state-average rows


class MarketPrice(db.Model, Serializer):
    """Weekly Agmarknet mandi prices. date = Monday of the week.
    Rows with market = STATE_MARKET are the state average used by the AI models;
    other rows are individual mandis (used for the 'compare mandis' table)."""
    __tablename__ = "market_prices"
    market_price_id = db.Column(db.Integer, primary_key=True)
    crop = db.Column(db.String(50), nullable=False)
    market = db.Column(db.String(80), nullable=False)
    district = db.Column(db.String(80))
    location = db.Column(db.String(60), nullable=False)       # state
    price = db.Column(db.Double, nullable=False)              # modal price, Rs per quintal
    arrivals_tonnes = db.Column(db.Double)                    # quantity that reached the market that week
    n_markets = db.Column(db.Integer)                         # state rows: how many mandis reported
    date = db.Column(db.Date, nullable=False)
    source = db.Column(db.String(60), default="Agmarknet")
    __table_args__ = (db.Index("ix_market_crop_loc_date", "crop", "location", "date"),
                      db.Index("ix_market_crop_market_date", "crop", "market", "date"),
                      db.UniqueConstraint("crop", "market", "location", "date", name="uq_market_crop_mkt_loc_date"),
                      db.CheckConstraint("price > 0", name="ck_market_price_positive"),
                      db.CheckConstraint("arrivals_tonnes IS NULL OR arrivals_tonnes >= 0",
                                         name="ck_market_arrivals_nonneg"))


class WeatherData(db.Model, Serializer):
    __tablename__ = "weather_data"
    weather_id = db.Column(db.Integer, primary_key=True)
    location = db.Column(db.String(60), nullable=False, index=True)
    date = db.Column(db.Date, nullable=False)
    temperature = db.Column(db.Double)
    humidity = db.Column(db.Double)
    rainfall_mm = db.Column(db.Double)
    rain_probability = db.Column(db.Double)
    weather_condition = db.Column(db.String(40))
    source = db.Column(db.String(40), default="NASA POWER")
    __table_args__ = (db.UniqueConstraint("location", "date", name="uq_weather_loc_date"),)


class PricePrediction(db.Model, Serializer):
    __tablename__ = "price_predictions"
    prediction_id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="SET NULL"), nullable=True, index=True)
    crop = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(60))
    current_price = db.Column(db.Double)
    predicted_7_days = db.Column(db.Double)
    predicted_15_days = db.Column(db.Double)
    predicted_30_days = db.Column(db.Double)
    confidence = db.Column(db.Double)
    farmer_price = db.Column(db.Double)                # the farmer's asking price (if from a product)
    price_date = db.Column(db.Date)                    # week of the latest market price used
    details_json = db.Column(db.Text)                  # full forecast: dates, likely ranges, reliability
    prediction_date = db.Column(db.DateTime, default=now)
    model_version = db.Column(db.String(80))

    @property
    def details(self):
        import json
        return json.loads(self.details_json) if self.details_json else {}


class DemandPrediction(db.Model, Serializer):
    __tablename__ = "demand_predictions"
    prediction_id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="SET NULL"), nullable=True)
    crop = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(60))
    expected_quantity = db.Column(db.Double)
    demand_level = db.Column(db.String(10))
    confidence = db.Column(db.Double)
    details_json = db.Column(db.Text)
    prediction_date = db.Column(db.DateTime, default=now)
    model_version = db.Column(db.String(80))

    @property
    def details(self):
        import json
        return json.loads(self.details_json) if self.details_json else {}


class AIRecommendation(db.Model, Serializer):
    __tablename__ = "ai_recommendations"
    recommendation_id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("farmers.farmer_id", ondelete="CASCADE"), index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="SET NULL"), nullable=True)
    crop = db.Column(db.String(50))
    location = db.Column(db.String(50))               # state the advice was made for
    current_price = db.Column(db.Double)               # farmer's price, Rs / quintal
    predicted_price = db.Column(db.Double)
    demand_level = db.Column(db.String(10))
    weather_risk = db.Column(db.String(10))
    crop_condition = db.Column(db.String(60))
    recommendation = db.Column(db.String(40))        # SELL NOW | WAIT 5-7 DAYS | CONSIDER AUCTION
    confidence = db.Column(db.Double)
    reasons = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    product = db.relationship("Product")


class CropAnalysis(db.Model, Serializer):
    __tablename__ = "crop_analysis"
    analysis_id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("farmers.farmer_id", ondelete="CASCADE"), index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="SET NULL"), nullable=True)
    image_path = db.Column(db.String(255))
    crop_name = db.Column(db.String(50))
    crop_condition = db.Column(db.String(60))        # "condition" is a reserved word in MySQL
    status = db.Column(db.String(30))
    confidence = db.Column(db.Double)
    model_version = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, default=now)


class ModelMetadata(db.Model, Serializer):
    __tablename__ = "model_metadata"
    model_id = db.Column(db.Integer, primary_key=True)
    model_key = db.Column(db.String(40), unique=True)
    model_name = db.Column(db.String(100))
    model_version = db.Column(db.String(80))
    training_date = db.Column(db.Date)
    accuracy = db.Column(db.Double)                   # accuracy (classifiers) or R2 (regressors)
    metrics_json = db.Column(db.Text)
    dataset_version = db.Column(db.String(150))
