"""
Leaf health check (deep learning) used by the website and POST /api/ai/crop-analyze.

Model : MobileNetV2 transfer learning, trained on real PlantVillage leaf photos (train.py)
Runs  : models/crop_model.onnx with onnxruntime (small, fast, no TensorFlow needed on the server)
Covers: Tomato, Potato and Maize leaves - healthy or 14 common diseases.

This is AI-assisted analysis. It does NOT replace an agricultural expert.
"""
import json
import os

import numpy as np

from ai_engine.crop_detection.preprocess import load_image

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MODEL_PATH = os.path.join(ROOT, "models", "crop_model.onnx")
LABELS_PATH = os.path.join(ROOT, "models", "crop_labels.json")
MIN_CONFIDENCE = 0.60          # below this the photo is unclear or not a supported leaf
_session, _labels = None, None

SUPPORTED_CROPS = ["Tomato", "Potato", "Maize"]

# Simple advice in plain language (based on common agronomy guidance - confirm with your local KVK / agri officer)
ADVICE = {
    "Healthy": "The leaf looks healthy. Keep watering and feeding the crop as usual.",
    "Bacterial Spot": "Small dark spots caused by bacteria. Remove badly affected leaves, avoid overhead "
                      "watering and ask your local agriculture officer about a copper spray.",
    "Early Blight": "Brown spots with rings (like a target). Remove the lower affected leaves, keep the field "
                    "clean and ask your agriculture officer about a suitable fungicide.",
    "Late Blight": "Dark, wet-looking patches that spread fast in cool, damp weather. Act quickly: remove "
                   "affected plants and contact your agriculture officer (KVK) for a fungicide.",
    "Leaf Mold": "Yellow patches on top and grey-green mould underneath. Improve air flow between plants "
                 "and reduce humidity.",
    "Septoria Leaf Spot": "Many small round spots with grey centres. Remove affected leaves and avoid wetting "
                          "the leaves when watering.",
    "Spider Mites": "Tiny pests under the leaves cause speckled, dry leaves. Spray water under the leaves "
                    "and ask your agriculture officer about a safe miticide.",
    "Target Spot": "Brown spots with rings. Remove affected leaves and keep good spacing between plants.",
    "Yellow Leaf Curl Virus": "Leaves curl up and turn yellow. The virus is spread by whiteflies - control "
                              "whiteflies and remove infected plants early.",
    "Mosaic Virus": "Light and dark green mottled pattern. Remove infected plants and wash hands and tools "
                    "after touching them.",
    "Cercospora Leaf Spot (Gray Leaf Spot)": "Long grey-brown spots on maize leaves. Rotate crops and ask "
                                             "your agriculture officer about a fungicide if it spreads.",
    "Common Rust": "Small reddish-brown powdery spots on maize leaves. Usually mild - watch the spread and "
                   "use resistant seed next season.",
    "Northern Leaf Blight": "Long cigar-shaped grey-green spots on maize leaves. Rotate crops and use "
                            "resistant varieties next season.",
}
CONDITION_NAMES = {
    "healthy": "Healthy", "Bacterial_spot": "Bacterial Spot", "Early_blight": "Early Blight",
    "Late_blight": "Late Blight", "Leaf_Mold": "Leaf Mold", "Septoria_leaf_spot": "Septoria Leaf Spot",
    "Spider_mites Two-spotted_spider_mite": "Spider Mites", "Target_Spot": "Target Spot",
    "Tomato_Yellow_Leaf_Curl_Virus": "Yellow Leaf Curl Virus", "Tomato_mosaic_virus": "Mosaic Virus",
    "Cercospora_leaf_spot Gray_leaf_spot": "Cercospora Leaf Spot (Gray Leaf Spot)", "Common_rust_": "Common Rust",
    "Northern_Leaf_Blight": "Northern Leaf Blight",
}


def model_available():
    return os.path.exists(MODEL_PATH) and os.path.exists(LABELS_PATH)


def _load():
    global _session, _labels
    if _session is None:
        if not model_available():
            raise RuntimeError("The leaf health model is not installed. Run: python ai_engine/crop_detection/train.py")
        import onnxruntime as ort
        _session = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])
        with open(LABELS_PATH) as f:
            _labels = json.load(f)
    return _session, _labels


def split_label(label):
    """'Corn_(maize)___Common_rust_' -> ('Maize', 'Common Rust')"""
    crop, _, cond = label.partition("___")
    crop = "Maize" if crop.startswith("Corn") else crop.replace("_", " ").split(",")[0].strip().title()
    return crop, CONDITION_NAMES.get(cond, cond.replace("_", " ").strip().title())


def analyze_crop_image(image_file, crop_hint=None):
    sess, labels = _load()
    img = load_image(image_file)
    x = np.expand_dims(np.asarray(img, dtype=np.float32), 0)        # raw 0-255 pixels, model scales itself
    probs = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    order = np.argsort(-probs)
    idx = int(order[0])
    conf = float(probs[idx])
    crop, cond = split_label(labels[idx])
    alternatives = [{"crop": split_label(labels[i])[0], "condition": split_label(labels[i])[1],
                     "confidence": round(float(probs[i]), 3)} for i in order[1:3]]
    result = {"crop": crop, "condition": cond, "confidence": round(conf, 3), "alternatives": alternatives,
              "mode": "deep-learning", "model_version": "MobileNetV2 v2.0 (PlantVillage)",
              "disclaimer": "AI-assisted leaf check. Not a replacement for an agricultural expert."}
    if conf < MIN_CONFIDENCE:
        result.update(status="Unclear photo", condition="Unclear",
                      recommendation="The AI is not sure about this photo. Take a clear, close photo of ONE leaf "
                                     "in daylight, filling most of the picture. Leaf check works for tomato, "
                                     "potato and maize leaves.")
        return result
    if crop_hint and crop_hint in SUPPORTED_CROPS and crop_hint != crop:
        result["note"] = f"You said this is {crop_hint}, but the leaf looks like {crop}. Please check the photo."
    healthy = cond == "Healthy"
    result["status"] = "Good Health" if healthy else "Attention Required"
    result["recommendation"] = ADVICE.get(cond, "Please show the plant to your local agriculture officer.")
    return result
