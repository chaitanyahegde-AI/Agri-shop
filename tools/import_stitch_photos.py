"""Put the photos from the Stitch design into the app.

1. Open tools/stitch_photos.html in Chrome (signed in to the Google account used for Stitch).
2. Press Ctrl+S, choose "Webpage, Complete", save. A folder "...stitch_photos_files" is created next to it.
3. Run:  venv\\Scripts\\python tools\\import_stitch_photos.py "path\\to\\stitch_photos_files"

Photos named after a crop (tomato.jpg, black_pepper.png ...) in the same folder are imported too.
Every photo is cropped to 4:3 and resized, so pages stay fast.
"""
import os
import re
import sys

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCTS = os.path.join(ROOT, "backend", "static", "images", "products")
SITE = os.path.join(ROOT, "backend", "static", "images", "site")

# start of each Stitch image id -> where it goes
STITCH = {
    "ALJJyrC4C0fzWXr1": ("products", "onion"),        # red onions in a burlap sack
    "ALJJyrC4vIFdr_wx": ("site", "onion_lot"),        # onion harvest lot (spare)
    "ALJJyrCZL6Ex7-15": ("products", "wheat"),
    "ALJJyrDEm2Ditp53": ("site", "hero"),             # green farm at golden hour
    "ALJJyrB4fAnfrhZT": ("site", "cat_vegetables"),
    "ALJJyrDjeKcpxqWg": ("site", "cat_fruits"),
    "ALJJyrB1v0kIDroD": ("site", "cat_plantation"),
    "ALJJyrBb60syUCWL": ("site", "cat_flowers"),
    "ALJJyrBRyAT_z8QW": ("products", "mango"),
    "ALJJyrAPS6_H-KcO": ("site", "login"),            # farmland in morning light
    "ALJJyrC09i4kgbcV": ("products", "tomato"),
    "ALJJyrBA-vJrH76N": ("products", "rice"),
    "ALJJyrATt64NcDHQ": ("products", "turmeric"),
    "ALJJyrBlA1aqI38m": ("site", "farmer"),           # farmer portrait
}
# Chrome saves the page's photos as unnamed.jpg, unnamed(1).jpg ... in page order
BY_POSITION = [("site", "farmer"), ("site", "onion_lot"), ("products", "wheat"), ("site", "hero"),
               ("site", "cat_vegetables"), ("site", "cat_fruits"), ("site", "cat_plantation"), ("site", "cat_flowers"),
               ("products", "onion"), ("products", "mango"), ("site", "login"), ("products", "tomato"),
               ("products", "rice"), ("products", "turmeric")]
SIZES = {"products": (960, 720), "site": (1600, 1200)}


def save(src, kind, name):
    im = Image.open(src)
    im = ImageOps.exif_transpose(im).convert("RGB")
    im = ImageOps.fit(im, SIZES[kind], Image.LANCZOS)
    folder = PRODUCTS if kind == "products" else SITE
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, name + ".jpg")
    im.save(out, "JPEG", quality=82, optimize=True, progressive=True)
    return out


def main(folder):
    crops = {os.path.splitext(f)[0] for f in os.listdir(PRODUCTS) if f.endswith(".svg")}
    done, skipped = [], []
    for f in sorted(os.listdir(folder)):
        path = os.path.join(folder, f)
        if not os.path.isfile(path):
            continue
        stem = os.path.splitext(f)[0]
        slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
        target = next((t for k, t in STITCH.items() if f.startswith(k)), None)
        m = re.fullmatch(r"unnamed(?:\s*\((\d+)\))?", stem)
        if not target and m and int(m.group(1) or 0) < len(BY_POSITION):
            target = BY_POSITION[int(m.group(1) or 0)]
        if not target and slug in crops:
            target = ("products", slug)
        elif not target and slug in ("hero", "login"):
            target = ("site", slug)
        if not target:
            skipped.append(f)
            continue
        try:
            done.append(save(path, *target))
        except Exception as e:  # noqa: BLE001 - not an image
            skipped.append(f"{f} ({e.__class__.__name__})")
    for d in done:
        print("added   ", os.path.relpath(d, ROOT))
    for s in skipped:
        print("skipped ", s)
    print(f"\n{len(done)} photos added. Refresh the browser to see them.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    main(sys.argv[1])
