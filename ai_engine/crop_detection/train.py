"""
Deep Learning: MobileNetV2 transfer learning for crop LEAF disease detection.

DATASET (real, labelled photos):
    PlantVillage (Hughes & Salathe, Penn State, 2015) - photos of healthy and diseased leaves.
    Download only the crops this app supports with:
        python datasets/download_plantvillage.py
    which creates datasets/crop_dataset/<class folder>/*.jpg, for example
        Tomato___Early_blight/   Tomato___healthy/   Potato___Late_blight/   Corn_(maize)___Common_rust_/

INSTALL (training only):  pip install -r requirements-dl.txt
RUN:                      python ai_engine/crop_detection/train.py
OUTPUT:
    models/crop_model.onnx     - the model the website uses (runs with onnxruntime, no TensorFlow needed)
    models/crop_labels.json    - class names in model output order
    ai_engine/model_metadata.json -> "crop_model" metrics (accuracy, precision, recall, F1, confusion matrix)

Pipeline: dataset -> per-class stratified 70/15/15 split -> resize 224x224 -> augmentation
          -> MobileNetV2 (ImageNet weights, frozen) + new softmax head -> train head
          -> fine-tune the last 30 layers -> evaluate on the untouched test split -> export to ONNX
"""
import argparse
import datetime as dt
import json
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from ai_engine.metadata import update_metadata  # noqa: E402

DATA_DIR = os.path.join(ROOT, "datasets", "crop_dataset")
OUT_DIR = os.path.join(ROOT, "models")
IMG_SIZE = (224, 224)
BATCH = 32
MODEL_VERSION = "MobileNetV2 v2.0 (PlantVillage)"
IMG_EXT = (".jpg", ".jpeg", ".png")


def list_split(data_dir, max_per_class, seed=42):
    """Returns class names and (paths, labels) for train / val / test, split per class (stratified)."""
    classes = sorted(d for d in os.listdir(data_dir)
                     if os.path.isdir(os.path.join(data_dir, d)) and not d.startswith("."))
    if len(classes) < 2:
        sys.exit("Put the crop image dataset inside datasets/crop_dataset/ first "
                 "(run: python datasets/download_plantvillage.py).")
    rng = random.Random(seed)
    splits = {"train": ([], []), "val": ([], []), "test": ([], [])}
    counts = {}
    for idx, c in enumerate(classes):
        files = sorted(f for f in os.listdir(os.path.join(data_dir, c)) if f.lower().endswith(IMG_EXT))
        rng.shuffle(files)
        files = files[:max_per_class]
        n = len(files)
        n_test, n_val = max(1, round(n * 0.15)), max(1, round(n * 0.15))
        parts = {"test": files[:n_test], "val": files[n_test:n_test + n_val], "train": files[n_test + n_val:]}
        for k, fs in parts.items():
            splits[k][0].extend(os.path.join(data_dir, c, f) for f in fs)
            splits[k][1].extend([idx] * len(fs))
        counts[c] = {k: len(v) for k, v in parts.items()}
    return classes, splits, counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DATA_DIR)
    ap.add_argument("--max-per-class", type=int, default=1000)
    ap.add_argument("--head-epochs", type=int, default=6)
    ap.add_argument("--fine-tune-epochs", type=int, default=3)
    args = ap.parse_args()

    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers
    from sklearn.metrics import classification_report, confusion_matrix

    tf.random.set_seed(42)
    classes, splits, counts = list_split(args.data_dir, args.max_per_class)
    print(f"{len(classes)} classes")
    for c in classes:
        print(f"  {c:55s} {counts[c]}")

    def load(path, label):
        img = tf.io.decode_image(tf.io.read_file(path), channels=3, expand_animations=False)
        img = tf.image.resize(img, IMG_SIZE)
        return tf.cast(img, tf.uint8), label

    def make_ds(key, shuffle):
        paths, labels = splits[key]
        ds = tf.data.Dataset.from_tensor_slices((paths, labels))
        ds = ds.map(load, num_parallel_calls=tf.data.AUTOTUNE).cache()
        if shuffle:
            ds = ds.shuffle(len(paths), seed=42, reshuffle_each_iteration=True)
        return ds.map(lambda x, y: (tf.cast(x, tf.float32), y)).batch(BATCH).prefetch(tf.data.AUTOTUNE)

    train_ds, val_ds, test_ds = make_ds("train", True), make_ds("val", False), make_ds("test", False)

    # class weights: some classes (e.g. Potato healthy) have far fewer photos
    y_train = np.array(splits["train"][1])
    cw = {i: len(y_train) / (len(classes) * max(1, (y_train == i).sum())) for i in range(len(classes))}

    augment = keras.Sequential([layers.RandomFlip("horizontal_and_vertical"), layers.RandomRotation(0.1),
                                layers.RandomZoom(0.1), layers.RandomContrast(0.15)], name="augment")
    rescale = layers.Rescaling(1 / 127.5, offset=-1.0, name="mobilenet_scale")      # 0..255 -> -1..1
    base = keras.applications.MobileNetV2(input_shape=IMG_SIZE + (3,), include_top=False, weights="imagenet")
    base.trainable = False
    gap = layers.GlobalAveragePooling2D()
    drop = layers.Dropout(0.25)
    head = layers.Dense(len(classes), activation="softmax", name="predictions")

    inp = keras.Input(shape=IMG_SIZE + (3,), name="image")
    out = head(drop(gap(base(rescale(augment(inp)), training=False))))
    model = keras.Model(inp, out)

    cb = [keras.callbacks.EarlyStopping(monitor="val_accuracy", patience=2, restore_best_weights=True)]
    model.compile(optimizer=keras.optimizers.Adam(1e-3), loss="sparse_categorical_crossentropy",
                  metrics=["accuracy"])
    model.fit(train_ds, validation_data=val_ds, epochs=args.head_epochs, class_weight=cw, callbacks=cb, verbose=2)

    if args.fine_tune_epochs > 0:
        base.trainable = True
        for layer in base.layers[:-30]:
            layer.trainable = False
        for layer in base.layers:                      # keep BatchNorm statistics fixed while fine-tuning
            if isinstance(layer, layers.BatchNormalization):
                layer.trainable = False
        model.compile(optimizer=keras.optimizers.Adam(1e-5), loss="sparse_categorical_crossentropy",
                      metrics=["accuracy"])
        model.fit(train_ds, validation_data=val_ds, epochs=args.fine_tune_epochs, class_weight=cw,
                  callbacks=cb, verbose=2)

    # inference model = same trained layers, without the augmentation step
    inf_in = keras.Input(shape=IMG_SIZE + (3,), name="image")
    inf_out = head(drop(gap(base(rescale(inf_in), training=False)), training=False))
    infer = keras.Model(inf_in, inf_out)

    y_true, y_pred = [], []
    for xb, yb in test_ds:
        y_true.extend(yb.numpy().tolist())
        y_pred.extend(np.argmax(infer.predict(xb, verbose=0), axis=1).tolist())
    report = classification_report(y_true, y_pred, labels=list(range(len(classes))), target_names=classes,
                                   output_dict=True, zero_division=0)
    print(classification_report(y_true, y_pred, labels=list(range(len(classes))), target_names=classes,
                                zero_division=0))
    cm = confusion_matrix(y_true, y_pred, labels=list(range(len(classes)))).tolist()

    os.makedirs(OUT_DIR, exist_ok=True)
    infer.save(os.path.join(OUT_DIR, "crop_model.keras"))
    onnx_path = os.path.join(OUT_DIR, "crop_model.onnx")
    import tf2onnx
    spec = (tf.TensorSpec((None,) + IMG_SIZE + (3,), tf.float32, name="image"),)

    @tf.function(input_signature=spec)
    def serve(x):
        return infer(x, training=False)

    tf2onnx.convert.from_function(serve, input_signature=spec, opset=13, output_path=onnx_path)
    with open(os.path.join(OUT_DIR, "crop_labels.json"), "w") as f:
        json.dump(classes, f, indent=1)

    # check that the exported ONNX model gives the same answers as Keras
    import onnxruntime as ort
    sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    xb, _ = next(iter(test_ds))
    diff = np.abs(sess.run(None, {sess.get_inputs()[0].name: xb.numpy()})[0] - infer.predict(xb, verbose=0)).max()
    print(f"ONNX vs Keras max difference: {diff:.6f}")

    per_class = {c: {"precision": round(report[c]["precision"], 4), "recall": round(report[c]["recall"], 4),
                     "f1": round(report[c]["f1-score"], 4), "support": int(report[c]["support"])} for c in classes}
    metrics = {"Accuracy": round(report["accuracy"], 4),
               "Precision": round(report["macro avg"]["precision"], 4),
               "Recall": round(report["macro avg"]["recall"], 4),
               "F1": round(report["macro avg"]["f1-score"], 4),
               "Per_class": per_class,
               "Confusion_matrix": {"labels": classes, "matrix": cm}}
    update_metadata("crop_model", {
        "model_name": "Leaf Disease Detection (MobileNetV2 transfer learning)", "model_version": MODEL_VERSION,
        "training_date": dt.date.today().isoformat(),
        "dataset_version": "PlantVillage (Hughes & Salathe 2015) - tomato, potato, maize leaves",
        "metrics": metrics, "train_rows": len(splits["train"][0]), "val_rows": len(splits["val"][0]),
        "test_rows": len(splits["test"][0]), "classes": classes})
    print(f"Saved {onnx_path}")


if __name__ == "__main__":
    main()
