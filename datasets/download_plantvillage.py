"""
Downloads the PlantVillage leaf images needed by the leaf health check (tomato, potato, maize) into
datasets/crop_dataset/<class folder>/.

Source: https://github.com/spMohanty/PlantVillage-Dataset (Hughes & Salathe, 2015, CC BY-SA 3.0),
pinned to commit 7f7ecc7e1eaca78107e3affe7cb5abd9427e139a. Only the 'raw/color' folders of the three crops
are fetched (about 1.4 GB) using a sparse git checkout - git must be installed.

Usage:
    python datasets/download_plantvillage.py
    python ai_engine/crop_detection/train.py
"""
import os
import shutil
import subprocess
import sys

REPO = "https://github.com/spMohanty/PlantVillage-Dataset"
COMMIT = "7f7ecc7e1eaca78107e3affe7cb5abd9427e139a"
PATTERNS = ["raw/color/Tomato___*", "raw/color/Potato___*", "raw/color/Corn_(maize)___*"]

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "crop_dataset")
CLONE = os.path.join(HERE, "raw", "PlantVillage-Dataset")


def run(*args, cwd=None):
    print("$", " ".join(args))
    subprocess.run(args, cwd=cwd, check=True)


def main():
    if shutil.which("git") is None:
        sys.exit("git is required. Install it from https://git-scm.com/ and run this script again.")
    os.makedirs(os.path.dirname(CLONE), exist_ok=True)
    if not os.path.isdir(os.path.join(CLONE, ".git")):
        run("git", "clone", "--filter=blob:none", "--no-checkout", REPO, CLONE)
    run("git", "sparse-checkout", "set", "--no-cone", *PATTERNS, cwd=CLONE)
    run("git", "checkout", "-q", COMMIT, cwd=CLONE)

    src_root = os.path.join(CLONE, "raw", "color")
    os.makedirs(TARGET, exist_ok=True)
    total = 0
    for name in sorted(os.listdir(src_root)):
        src = os.path.join(src_root, name)
        if not os.path.isdir(src) or not name.startswith(("Tomato___", "Potato___", "Corn_(maize)___")):
            continue
        dst = os.path.join(TARGET, name)
        if os.path.lexists(dst):
            if os.path.islink(dst):
                os.unlink(dst)
            else:
                shutil.rmtree(dst)
        shutil.copytree(src, dst)
        n = len(os.listdir(dst))
        total += n
        print(f"  {name:55s} {n:6d} images")
    print(f"Done: {total:,} images in {TARGET}")


if __name__ == "__main__":
    main()
