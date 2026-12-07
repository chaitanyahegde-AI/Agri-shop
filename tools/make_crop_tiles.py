"""Draws the clean name tiles used for crops that have no photo yet (backend/static/images/products/<crop>.svg).
A photo saved as <crop>.jpg next to the tile is shown instead. Run: python tools/make_crop_tiles.py"""
import os
import re
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from utils.helpers import CROP_CATEGORY  # noqa: E402

# category -> (light, mid, ink)
TINT = {"Vegetables": ("#F0FDF4", "#BBF7D0", "#14532D"), "Fruits": ("#FFFBEB", "#FDE68A", "#78350F"),
        "Grains": ("#FEFCE8", "#FEF08A", "#713F12"), "Pulses": ("#FFF7ED", "#FED7AA", "#7C2D12"),
        "Spices": ("#FEF2F2", "#FECACA", "#7F1D1D"), "Oilseeds": ("#FEFCE8", "#FDE047", "#713F12"),
        "Plantation Crops": ("#F7F3EE", "#E7D5C1", "#5B3A1E"), "Commercial Crops": ("#F8FAFC", "#E2E8F0", "#1E293B"),
        "Flowers": ("#FDF2F8", "#FBCFE8", "#831843"), "Other": ("#F8FAFC", "#E2E8F0", "#1E293B")}


def tile(name, cat):
    a, b, ink = TINT.get(cat, TINT["Other"])
    size = 64 if len(name) <= 10 else (54 if len(name) <= 14 else 46)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" width="800" height="600">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>
<radialGradient id="r" cx=".85" cy=".1" r=".9"><stop offset="0" stop-color="#fff" stop-opacity=".7"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
<rect width="800" height="600" fill="url(#g)"/><rect width="800" height="600" fill="url(#r)"/>
<text x="640" y="560" font-family="Inter,Segoe UI,system-ui,Arial,sans-serif" font-size="520" font-weight="700" fill="{ink}" fill-opacity=".06" text-anchor="middle">{escape(name[0])}</text>
<text x="400" y="272" font-family="Inter,Segoe UI,system-ui,Arial,sans-serif" font-size="22" font-weight="600" letter-spacing="4" fill="{ink}" fill-opacity=".55" text-anchor="middle">{escape(cat.upper())}</text>
<text x="400" y="342" font-family="Inter,Segoe UI,system-ui,Arial,sans-serif" font-size="{size}" font-weight="650" letter-spacing="-1.5" fill="{ink}" text-anchor="middle">{escape(name)}</text>
</svg>
'''


def main():
    out = os.path.join(ROOT, "backend", "static", "images", "products")
    for crop, cat in CROP_CATEGORY.items():
        slug = re.sub(r"[^a-z0-9]+", "_", crop.lower()).strip("_")
        open(os.path.join(out, slug + ".svg"), "w", encoding="utf-8").write(tile(crop, cat))
    open(os.path.join(out, "default.svg"), "w", encoding="utf-8").write(tile("Fresh produce", "Other"))
    print(len(CROP_CATEGORY) + 1, "tiles written")


if __name__ == "__main__":
    main()
