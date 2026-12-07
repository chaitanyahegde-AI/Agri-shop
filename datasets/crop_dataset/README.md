# Leaf photos for the leaf health model

This folder is filled by:

    python datasets/download_plantvillage.py

It downloads the PlantVillage photos (Hughes & Salathé, Penn State, 2015) for the 17 classes the app supports
(tomato, potato, maize), for example `Tomato___Early_blight/`, `Potato___healthy/`, `Corn_(maize)___Common_rust_/`.
The photos are not stored in git (about 1 GB).

Then train with:  `python ai_engine/crop_detection/train.py`  (see docs/DL.md). The trained model is already
included in `models/`, so this is only needed to retrain.
