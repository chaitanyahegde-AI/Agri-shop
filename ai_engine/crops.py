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
}
PRICE_CROPS = list(CROP_COMMODITIES)
COMMODITY_TO_CROP = {c: crop for crop, cs in CROP_COMMODITIES.items() for c in cs}

# Sanity range for a modal price in Rs per quintal (removes typing errors such as prices entered per kg)
PRICE_RANGE = {"Tomato": (100, 15000), "Onion": (100, 15000), "Potato": (100, 10000), "Rice": (1000, 20000),
               "Wheat": (800, 10000), "Maize": (500, 6000), "Mango": (500, 40000), "Banana": (300, 15000),
               "Chilli": (2000, 80000), "Turmeric": (2000, 60000),
               "Arecanut": (15000, 100000), "Copra": (3000, 60000), "Black Pepper": (15000, 120000),
               "Ginger": (500, 30000), "Groundnut": (2000, 15000), "Ragi": (1000, 8000), "Jowar": (800, 9000),
               "Tur (Red Gram)": (2500, 15000), "Cotton": (2500, 14000), "Jaggery": (1500, 10000)}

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


def keep_variety(crops, varieties):
    """True for rows whose variety is usable for their crop (pandas Series in, boolean Series out)."""
    ok = crops.notna()
    for crop, allowed in VARIETIES.items():
        is_crop = crops == crop
        v = varieties.astype(str).str.strip().str.lower() if varieties is not None else None
        ok &= ~is_crop | (v.isin(allowed) if v is not None else False)
    return ok
