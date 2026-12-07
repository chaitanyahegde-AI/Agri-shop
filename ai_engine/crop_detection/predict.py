"""
AI-assisted crop image analysis used by POST /api/ai/crop-analyze.

* If models/crop_model.keras exists (trained with train.py) and TensorFlow is
  installed -> the MobileNetV2 deep-learning model is used.
* Otherwise -> a lightweight "demo mode" colour analysis is used so the
  prototype still works on any laptop. The result is clearly labelled so.

This is AI-ASSISTED analysis. It does NOT replace an agricultural expert.
"""
import os
import json

import numpy as np

from ai_engine.crop_detection.preprocess import load_image

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MODEL_PATH = os.path.join(ROOT, "models", "crop_model.keras")
LABELS_PATH = os.path.join(ROOT, "models", "crop_labels.json")
_model, _labels, _tried = None, None, False

ADVICE = {
    "Healthy": "Produce looks healthy. Good for direct listing at standard / premium price.",
    "Early Blight": "Brown concentric spots seen. Remove affected leaves/fruits, sort produce before sale "
                    "and consult your local agriculture officer (KVK) about fungicide.",
    "Late Blight": "Dark water-soaked patches seen. Sell quickly after sorting; consult an expert.",
    "Leaf Spot / Blemishes": "Some spots or blemishes detected. Sort and grade the produce; "
                             "consider a lower grade price or auction.",
    "Over-ripe / Decay signs": "Signs of over-ripening or decay. Sell immediately and separate damaged produce.",
}


def _try_load_dl():
    global _model, _labels, _tried
    if _tried:
        return _model is not None
    _tried = True
    if not os.path.exists(MODEL_PATH):
        return False
    try:
        from tensorflow import keras
        _model = keras.models.load_model(MODEL_PATH)
        with open(LABELS_PATH) as f:
            _labels = json.load(f)
        return True
    except Exception:
        _model = None
        return False


def _split_label(label):
    # PlantVillage labels look like "Tomato___Early_blight"
    crop, _, cond = label.partition("___")
    cond = cond.replace("_", " ").strip().title() or "Healthy"
    return crop.replace("_", " ").split(",")[0].strip().title(), cond


def _demo_colour_analysis(img, crop_hint):
    """Colour-based analysis (no deep learning). Measures share of healthy colours vs brown/dark spots."""
    hsv = np.asarray(img.convert("HSV"), dtype=np.float32)
    h, s, v = hsv[..., 0] * 360 / 255, hsv[..., 1] / 255, hsv[..., 2] / 255
    obj = (s > 0.25) & (v > 0.15)                            # ignore white/grey background
    total = max(int(obj.sum()), 1)
    brown = obj & (h >= 15) & (h <= 45) & (v < 0.55)         # brown / necrotic spots
    dark = obj & (v < 0.22)                                   # very dark rot
    yellow = obj & (h > 45) & (h < 65) & (s > 0.45) & (v > 0.55)
    brown_r, dark_r, yellow_r = brown.sum() / total, dark.sum() / total, yellow.sum() / total
    damage = brown_r + 0.8 * dark_r + 0.3 * yellow_r
    if damage < 0.06:
        cond, conf = "Healthy", 0.90 - damage
    elif damage < 0.15:
        cond, conf = "Leaf Spot / Blemishes", 0.70 + damage
    elif dark_r > brown_r:
        cond, conf = "Over-ripe / Decay signs", 0.72
    else:
        cond, conf = "Early Blight", 0.70 + min(damage, 0.2)
    return crop_hint or "Unknown", cond, float(min(conf, 0.95))


def analyze_crop_image(image_file, crop_hint=None):
    img = load_image(image_file)
    if _try_load_dl():
        # the saved model contains its own MobileNetV2 normalisation layer, so raw 0-255 pixels go in
        probs = _model.predict(np.expand_dims(np.asarray(img, dtype=np.float32), 0), verbose=0)[0]
        idx = int(np.argmax(probs))
        crop, cond = _split_label(_labels[idx])
        conf, mode, version = float(probs[idx]), "deep-learning", "MobileNetV2 v1.0"
    else:
        crop, cond, conf = _demo_colour_analysis(img, crop_hint)
        mode, version = "demo-colour-analysis", "Demo colour analyser v1.0 (MobileNetV2 not trained yet)"

    healthy = cond.lower() == "healthy"
    return {
        "crop": crop,
        "condition": cond,
        "confidence": round(conf, 3),
        "status": "Good Quality" if healthy else "Attention Required",
        "recommendation": ADVICE.get(cond, "Please inspect the produce and consult an agriculture expert."),
        "mode": mode,
        "model_version": version,
        "disclaimer": "AI-assisted crop analysis. Not a replacement for an agricultural expert.",
    }
