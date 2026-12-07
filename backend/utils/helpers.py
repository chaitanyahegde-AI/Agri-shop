import os
import re
import uuid
import secrets
from datetime import datetime

from flask import current_app
from PIL import Image
from werkzeug.utils import secure_filename

CROP_CATEGORY = {"Tomato": "Vegetables", "Onion": "Vegetables", "Potato": "Vegetables",
                 "Rice": "Grains", "Wheat": "Grains", "Maize": "Grains",
                 "Mango": "Fruits", "Banana": "Fruits", "Chilli": "Spices", "Turmeric": "Spices",
                 "Arecanut": "Plantation Crops", "Coconut": "Plantation Crops", "Copra": "Plantation Crops",
                 "Coffee": "Plantation Crops", "Black Pepper": "Spices", "Cardamom": "Spices", "Ginger": "Spices",
                 "Groundnut": "Oilseeds", "Ragi": "Grains", "Jowar": "Grains", "Tur (Red Gram)": "Pulses",
                 "Cotton": "Commercial Crops", "Jaggery": "Commercial Crops"}
STATES = ["Karnataka", "Maharashtra", "Tamil Nadu", "Telangana", "Andhra Pradesh"]


def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]


def save_image(file_storage, subfolder="crops"):
    """Validates (extension + real image content) and saves an uploaded image.
    Returns the path relative to /static, or raises ValueError."""
    if not file_storage or not file_storage.filename:
        raise ValueError("No image selected.")
    if not allowed_image(file_storage.filename):
        raise ValueError("Invalid crop image: only PNG, JPG, JPEG or WEBP files are allowed.")
    try:
        img = Image.open(file_storage.stream)
        img.verify()                                  # make sure it is really an image
    except Exception:
        raise ValueError("Invalid crop image: the file is not a valid picture.")
    file_storage.stream.seek(0)
    ext = secure_filename(file_storage.filename).rsplit(".", 1)[1].lower()
    name = f"{uuid.uuid4().hex[:16]}.{ext}"
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], subfolder)
    os.makedirs(folder, exist_ok=True)
    file_storage.save(os.path.join(folder, name))
    return f"uploads/{subfolder}/{name}"


def static_path(rel):
    return os.path.join(current_app.root_path, "static", rel)


def new_ref(prefix):
    return f"{prefix}{datetime.now().strftime('%y%m%d')}{secrets.token_hex(3).upper()}"


def state_from_location(location, default="Karnataka"):
    if location:
        for s in STATES:
            if s.lower() in location.lower():
                return s
    return default


def datefmt(value, fmt="%d %b %Y"):
    """'2026-12-14' or a date -> '14 Dec 2026' (empty text for missing values)."""
    if not value:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.strptime(value[:10], "%Y-%m-%d")
        except ValueError:
            return value
    return value.strftime(fmt)


def crop_image(crop):
    """Default picture for a crop: 'Black Pepper' -> images/products/black_pepper.svg (default.svg if none)."""
    import re
    slug = re.sub(r"[^a-z0-9]+", "_", (crop or "").lower()).strip("_")
    path = f"images/products/{slug}.svg"
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", path)
    return path if slug and os.path.exists(here) else "images/products/default.svg"


# other common names (whole words) -> crop
CROP_ALIASES = {"tur": "Tur (Red Gram)", "toor": "Tur (Red Gram)", "arhar": "Tur (Red Gram)",
                "red gram": "Tur (Red Gram)", "supari": "Arecanut", "betelnut": "Arecanut", "areca": "Arecanut",
                "finger millet": "Ragi", "sorghum": "Jowar", "gur": "Jaggery", "bella": "Jaggery",
                "peanut": "Groundnut", "kapas": "Cotton", "elaichi": "Cardamom"}


def base_crop(name):
    """'Fresh Tomato (Hybrid)' -> 'Tomato', 'Toor' -> 'Tur (Red Gram)'"""
    low = (name or "").lower()
    for crop in CROP_CATEGORY:
        if crop.lower() in low:
            return crop
    for alias, crop in CROP_ALIASES.items():
        if re.search(rf"\b{alias}\b", low):
            return crop
    return (name or "").strip().title()


def inr(value, decimals=0):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "₹0"
    s = f"{value:,.{decimals}f}"
    # Indian grouping: 1,23,456
    neg = s.startswith("-")
    s = s.lstrip("-")
    whole, _, frac = s.partition(".")
    whole = whole.replace(",", "")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if neg else "") + "₹" + whole + (("." + frac) if frac else "")
