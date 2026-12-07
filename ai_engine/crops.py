"""
One list of crops for the whole project: the dataset builder, the price importer, the price model and the website
all read it from here, so they always agree.
"""

# Crops with real Agmarknet mandi prices -> the Agmarknet commodity names that belong to them.
# The ORDER matters: the price model uses a crop's position as a feature (new crops are added at the end).
CROP_COMMODITIES = {
    "Tomato": ["Tomato"], "Onion": ["Onion"], "Potato": ["Potato"],
    "Rice": ["Rice"], "Wheat": ["Wheat"], "Maize": ["Maize"],
    "Mango": ["Mango"], "Banana": ["Banana"],
    "Chilli": ["Dry Chillies"], "Turmeric": ["Turmeric"],
    "Arecanut": ["Arecanut(Betelnut/Supari)"],
    "Copra": ["Copra"],
    "Black Pepper": ["Black pepper", "Black Pepper"],
    "Ginger": ["Ginger(Green)"],
    "Groundnut": ["Groundnut"],
    "Ragi": ["Ragi (Finger Millet)", "Ragi(Finger Millet)"],
    "Jowar": ["Jowar(Sorghum)"],
    "Tur (Red Gram)": ["Arhar (Tur/Red Gram)(Whole)"],
    "Cotton": ["Cotton"],
    "Jaggery": ["Gur(Jaggery)"],
    # everyday vegetables
    "Beans": ["Beans", "French Beans (Frasbean)"],
    "Brinjal": ["Brinjal"],
    "Cabbage": ["Cabbage"],
    "Cauliflower": ["Cauliflower"],
    "Carrot": ["Carrot"],
    "Lady Finger": ["Bhindi(Ladies Finger)", "Ladies Finger"],
    "Capsicum": ["Capsicum"],
    "Cucumber": ["Cucumbar(Kheera)"],
    "Beetroot": ["Beetroot"],
    "Green Chilli": ["Green Chilli"],
    "Drumstick": ["Drumstick"],
    "Bitter Gourd": ["Bitter gourd"],
    "Bottle Gourd": ["Bottle gourd"],
    "Ridge Gourd": ["Ridgeguard(Tori)", "Ridge gourd(Tori)"],
    "Radish": ["Raddish"],
    "Pumpkin": ["Pumpkin", "Sweet Pumpkin"],
    "Green Peas": ["Green Peas", "Peas Wet"],
    "Garlic": ["Garlic"],
    "Sweet Potato": ["Sweet Potato"],
}
PRICE_CROPS = list(CROP_COMMODITIES)
COMMODITY_TO_CROP = {c: crop for crop, cs in CROP_COMMODITIES.items() for c in cs}

# Sanity range for a modal price in Rs per quintal (removes typing errors such as prices entered per kg)
PRICE_RANGE = {"Tomato": (100, 15000), "Onion": (100, 15000), "Potato": (100, 10000), "Rice": (1000, 20000),
               "Wheat": (800, 10000), "Maize": (500, 6000), "Mango": (500, 40000), "Banana": (300, 15000),
               "Chilli": (2000, 80000), "Turmeric": (2000, 60000),
               "Arecanut": (15000, 100000), "Copra": (3000, 60000), "Black Pepper": (15000, 120000),
               "Ginger": (500, 30000), "Groundnut": (2000, 15000), "Ragi": (1000, 8000), "Jowar": (800, 9000),
               "Tur (Red Gram)": (2500, 15000), "Cotton": (2500, 14000), "Jaggery": (1500, 10000),
               "Beans": (300, 15000), "Brinjal": (200, 10000), "Cabbage": (100, 6000), "Cauliflower": (200, 10000),
               "Carrot": (300, 12000), "Lady Finger": (300, 12000), "Capsicum": (500, 15000),
               "Cucumber": (200, 8000), "Beetroot": (200, 8000), "Green Chilli": (500, 15000),
               "Drumstick": (500, 40000), "Bitter Gourd": (500, 12000), "Bottle Gourd": (200, 8000),
               "Ridge Gourd": (300, 12000), "Radish": (100, 6000), "Pumpkin": (100, 6000),
               "Green Peas": (800, 20000), "Garlic": (1000, 40000), "Sweet Potato": (300, 8000)}

# Spoils within days: the price model and the selling advice treat these differently
PERISHABLE = {"Tomato", "Onion", "Potato", "Mango", "Banana", "Beans", "Brinjal", "Cabbage", "Cauliflower", "Carrot",
              "Lady Finger", "Capsicum", "Cucumber", "Beetroot", "Green Chilli", "Drumstick", "Bitter Gourd",
              "Bottle Gourd", "Ridge Gourd", "Radish", "Green Peas", "Sweet Potato"}

# Arecanut prices differ 3-5 times between varieties (dry Rashi ~Rs 42,000/quintal, green 'Sippegotu' ~Rs 13,000).
# One median over all varieties would mislead, so only the main dry (processed) arecanut varieties are used.
# Rows without a variety name are not used for arecanut.
VARIETIES = {"Arecanut": {"rashi", "chali", "bette", "api", "new variety", "ripe", "tattibettee", "saraku"}}

# Sold on Agri Shop, but there is no usable mandi price series - the website explains why instead of guessing.
NO_MANDI_PRICES = {
    "Coconut": "Mandis report coconut prices in different units (per nut, per 1,000 nuts or per quintal), so one "
               "comparable price cannot be made. See Copra (dried coconut) prices, or ask your local APMC.",
    "Coffee": "Coffee is sold mainly through curing works, traders and auctions, not regulated mandis, so there are "
              "no mandi prices. Check the Coffee Board of India's daily prices.",
    "Cardamom": "Cardamom is sold mainly through Spices Board e-auctions, not regulated mandis, so there are no "
                "mandi prices. Check the Spices Board of India's auction prices.",
}
_FLOWERS = ("Flower prices are rarely reported to Agmarknet for these states (only a few records, mostly from "
            "Delhi), so there is no reliable mandi price or forecast. Flowers are traded daily at flower markets.")
_LEAFY = ("Leafy greens are sold by the bunch, and their mandi prices are reported only rarely, so there is no "
          "reliable mandi price or forecast.")
FLOWERS = ["Marigold", "Jasmine", "Rose", "Chrysanthemum", "Crossandra", "Tuberose"]
LEAFY_GREENS = ["Coriander Leaves", "Spinach", "Methi Leaves"]
NO_MANDI_PRICES.update({c: _FLOWERS for c in FLOWERS})
NO_MANDI_PRICES.update({c: _LEAFY for c in LEAFY_GREENS})


def keep_variety(crops, varieties):
    """True for rows whose variety is usable for their crop (pandas Series in, boolean Series out)."""
    ok = crops.notna()
    for crop, allowed in VARIETIES.items():
        is_crop = crops == crop
        v = varieties.astype(str).str.strip().str.lower() if varieties is not None else None
        ok &= ~is_crop | (v.isin(allowed) if v is not None else False)
    return ok
