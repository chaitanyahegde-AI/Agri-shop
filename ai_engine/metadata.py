"""Small helper that stores AI model versions + metrics in ai_engine/model_metadata.json
(the backend also copies these into the model_metadata MySQL table)."""
import json
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_metadata.json")


def load_metadata():
    if os.path.exists(PATH):
        with open(PATH) as f:
            return json.load(f)
    return {}


def update_metadata(key, info):
    data = load_metadata()
    data[key] = info
    with open(PATH, "w") as f:
        json.dump(data, f, indent=2)
