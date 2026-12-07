# Deep learning: leaf health check

Model: **MobileNetV2** pre-trained on ImageNet, with transfer learning to 17 PlantVillage leaf classes
(tomato 10, potato 3, maize 4). Code: `ai_engine/crop_detection/`.

```
datasets/crop_dataset/<class>/*.jpg
  → per-class stratified split 70% train / 15% validation / 15% test   (max 1,000 photos per class)
  → resize 224×224 → MobileNetV2 preprocessing (scale to [-1, 1])
  → augmentation on training photos: flip, rotation, zoom, contrast
  → MobileNetV2 (ImageNet weights, frozen) → GlobalAveragePooling → Dropout → Dense softmax (17)
  → train the head (Adam 1e-3, class weights, early stopping on validation)
  → unfreeze the last 30 layers → fine-tune (Adam 1e-5)
  → evaluate on the untouched test photos: accuracy, precision, recall, F1, per-class table, confusion matrix
  → export to ONNX: models/crop_model.onnx + models/crop_labels.json
```

**Test results (2,247 photos the model never saw):** accuracy 89.5%, precision 90.0%, recall 89.3%, F1 88.9% (macro).
The per-class table and the confusion matrix are in **Admin → Model Accuracy**. The strengths and weak classes are
explained in [ML.md](ML.md#4-leaf-health-check-mobilenetv2-ai_enginecrop_detection).

## Running it

The website loads `models/crop_model.onnx` with **onnxruntime**, which is installed by `requirements.txt`.
**TensorFlow is not needed to use the app.** One prediction takes about 50 ms on a laptop CPU.

`predict.py` resizes the photo, runs the model and returns the crop, the condition, the confidence and the
two next-best answers. Below **60% confidence** it answers "photo not clear enough" instead of guessing.

## Retraining (optional)

```bash
python datasets/download_plantvillage.py         # downloads the 17 classes into datasets/crop_dataset/ (~1 GB)
pip install -r requirements-dl.txt               # TensorFlow + tf2onnx (~600 MB, Python 3.10–3.13)
python ai_engine/crop_detection/train.py         # 30–90 min on a laptop CPU; Google Colab with a GPU: ~10 min
```

Options: `--max-per-class 1000`, `--head-epochs 6`, `--fine-tune-epochs 3`.
Restart the app afterwards. The new model and its metrics are picked up automatically.

Every result is labelled **"AI-assisted leaf check. Not a replacement for an agricultural expert."**
