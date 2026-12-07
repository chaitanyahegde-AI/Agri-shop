"""
One command to train the ML models from the real datasets in datasets/.
Run from project root:   python ai_engine/train_all.py          (about 2 minutes)

  1. Price prediction  (XGBoost)        -> ai_engine/price_prediction/model.pkl
  2. Market arrivals   (Random Forest)  -> ai_engine/demand_prediction/model.pkl

The leaf health model (deep learning) is trained separately because it needs the image dataset
and TensorFlow:  python datasets/download_plantvillage.py  then  python ai_engine/crop_detection/train.py
To rebuild the datasets themselves from the original sources:  python datasets/build_datasets.py
"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def run(script):
    print(f"\n>>> python {script}")
    subprocess.check_call([sys.executable, os.path.join(ROOT, script)], cwd=ROOT)


if __name__ == "__main__":
    if not os.path.exists(os.path.join(ROOT, "datasets", "market_prices.csv")):
        run("datasets/build_datasets.py")
    run("ai_engine/price_prediction/train.py")
    run("ai_engine/demand_prediction/train.py")
    print("\nAll ML models trained.")
