"""
One command to (re)create the datasets and train all ML models.
Run from project root:   python ai_engine/train_all.py
(Deep-learning crop model is trained separately - see ai_engine/crop_detection/train.py)
"""
import os
import sys
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def run(script):
    print(f"\n>>> python {script}")
    subprocess.check_call([sys.executable, os.path.join(ROOT, script)], cwd=ROOT)


if __name__ == "__main__":
    if not os.path.exists(os.path.join(ROOT, "datasets", "market_prices.csv")):
        run("datasets/generate_data.py")
    run("ai_engine/price_prediction/train.py")
    run("ai_engine/demand_prediction/train.py")
    print("\nAll ML models trained.")
