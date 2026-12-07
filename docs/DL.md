# Deep Learning — crop image analysis

Model: **MobileNetV2** pre-trained on ImageNet + transfer learning (`ai_engine/crop_detection/train.py`).

```
Image → resize 224×224 → normalise to [-1,1] → augmentation (flip, rotate, zoom, contrast)
      → MobileNetV2 (frozen) → GlobalAveragePooling2D → Dropout → Dense(128, relu) → Dense(softmax)
Train head 5 epochs (Adam 1e-3) → unfreeze last 30 layers → fine-tune 3 epochs (Adam 1e-5)
Split: 70% train / 15% validation / 15% test
Metrics: accuracy, precision, recall, F1, confusion matrix  → saved to model_metadata
Saved: models/crop_model.keras + models/crop_labels.json
```

Dataset: PlantVillage (download from Kaggle, put class folders in `datasets/crop_dataset/`). Classes look like
`Tomato___Early_blight`, `Tomato___healthy`, `Potato___Late_blight`.

Run: `pip install -r requirements-dl.txt` then `python ai_engine/crop_detection/train.py`
(Tip: Google Colab with GPU trains in ~10 minutes; copy the two output files into `models/`.)

**Before training**, `predict.py` uses a clearly labelled *demo colour analyser* (share of brown/dark spots on the
produce) so the website works on any laptop. After `models/crop_model.keras` exists and TensorFlow is installed,
the deep learning model is used automatically.

Output is always labelled **"AI-assisted crop analysis — not a replacement for an agricultural expert."**
