"""
Deep Learning: MobileNetV2 transfer learning for crop disease / quality detection.

DATASET (download yourself - it is large, ~1-2 GB):
    PlantVillage dataset (Kaggle: "PlantVillage Dataset" / "New Plant Diseases Dataset").
    Put the class folders inside datasets/crop_dataset/ like this:

        datasets/crop_dataset/
            Tomato___Early_blight/      *.jpg
            Tomato___Late_blight/       *.jpg
            Tomato___healthy/           *.jpg
            Potato___Early_blight/      *.jpg
            Potato___healthy/           *.jpg
            ...

INSTALL:  pip install -r requirements-dl.txt     (TensorFlow is big, ~500 MB)
RUN:      python ai_engine/crop_detection/train.py
OUTPUT:   models/crop_model.keras  + models/crop_labels.json

Pipeline: dataset -> train/val/test split -> resize 224x224 -> normalisation -> augmentation
          -> MobileNetV2 (ImageNet weights, frozen) -> GlobalAveragePooling -> Dense -> Softmax
          -> train head -> fine-tune last layers -> evaluate (accuracy, precision, recall, F1, confusion matrix)
"""
import os
import sys
import json
import datetime as dt

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from ai_engine.metadata import update_metadata  # noqa: E402

DATA_DIR = os.path.join(ROOT, "datasets", "crop_dataset")
OUT_DIR = os.path.join(ROOT, "models")
IMG_SIZE = (224, 224)
BATCH = 32
MODEL_VERSION = "MobileNetV2 v1.0"


def main():
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers
    from sklearn.metrics import classification_report, confusion_matrix

    if not os.path.isdir(DATA_DIR) or len([d for d in os.listdir(DATA_DIR) if not d.startswith(".")
                                           and os.path.isdir(os.path.join(DATA_DIR, d))]) < 2:
        sys.exit("Put the crop image dataset (one folder per class) inside datasets/crop_dataset/ first.")

    # 70% train / 15% validation / 15% test
    train_ds = keras.utils.image_dataset_from_directory(DATA_DIR, validation_split=0.3, subset="training",
                                                        seed=42, image_size=IMG_SIZE, batch_size=BATCH)
    rest_ds = keras.utils.image_dataset_from_directory(DATA_DIR, validation_split=0.3, subset="validation",
                                                       seed=42, image_size=IMG_SIZE, batch_size=BATCH)
    class_names = train_ds.class_names
    n_rest = tf.data.experimental.cardinality(rest_ds).numpy()
    val_ds, test_ds = rest_ds.take(n_rest // 2), rest_ds.skip(n_rest // 2)

    augment = keras.Sequential([layers.RandomFlip("horizontal"), layers.RandomRotation(0.1),
                                layers.RandomZoom(0.1), layers.RandomContrast(0.1)])
    base = keras.applications.MobileNetV2(input_shape=IMG_SIZE + (3,), include_top=False, weights="imagenet")
    base.trainable = False

    inputs = keras.Input(shape=IMG_SIZE + (3,))
    x = augment(inputs)
    x = keras.applications.mobilenet_v2.preprocess_input(x)       # normalisation to [-1, 1]
    x = base(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.2)(x)
    x = layers.Dense(128, activation="relu")(x)
    outputs = layers.Dense(len(class_names), activation="softmax")(x)
    model = keras.Model(inputs, outputs)

    AUTOTUNE = tf.data.AUTOTUNE
    train_ds, val_ds, test_ds = [d.prefetch(AUTOTUNE) for d in (train_ds, val_ds, test_ds)]

    model.compile(optimizer=keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy",
                  metrics=["accuracy"])
    model.fit(train_ds, validation_data=val_ds, epochs=5)

    # fine-tuning: unfreeze the last 30 layers of MobileNetV2
    base.trainable = True
    for layer in base.layers[:-30]:
        layer.trainable = False
    model.compile(optimizer=keras.optimizers.Adam(1e-5), loss="sparse_categorical_crossentropy",
                  metrics=["accuracy"])
    model.fit(train_ds, validation_data=val_ds, epochs=3)

    y_true, y_pred = [], []
    for xb, yb in test_ds:
        y_true.extend(yb.numpy().tolist())
        y_pred.extend(np.argmax(model.predict(xb, verbose=0), axis=1).tolist())
    report = classification_report(y_true, y_pred, target_names=class_names, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred).tolist()
    print(classification_report(y_true, y_pred, target_names=class_names, zero_division=0))

    os.makedirs(OUT_DIR, exist_ok=True)
    model.save(os.path.join(OUT_DIR, "crop_model.keras"))
    with open(os.path.join(OUT_DIR, "crop_labels.json"), "w") as f:
        json.dump(class_names, f)

    metrics = {"Accuracy": round(report["accuracy"], 4),
               "Precision": round(report["macro avg"]["precision"], 4),
               "Recall": round(report["macro avg"]["recall"], 4),
               "F1": round(report["macro avg"]["f1-score"], 4),
               "Confusion_matrix": {"labels": class_names, "matrix": cm}}
    update_metadata("crop_model", {"model_name": "Crop Analysis (MobileNetV2 transfer learning)",
                                   "model_version": MODEL_VERSION,
                                   "training_date": dt.date.today().isoformat(),
                                   "dataset_version": "PlantVillage", "metrics": metrics})
    print("Saved models/crop_model.keras")


if __name__ == "__main__":
    main()
