"""Image preprocessing for crop analysis: resize to 224x224 + normalise (MobileNetV2 input)."""
import numpy as np
from PIL import Image

IMG_SIZE = (224, 224)


def load_image(path_or_file):
    img = Image.open(path_or_file).convert("RGB")
    return img.resize(IMG_SIZE)


def to_mobilenet_array(img):
    """MobileNetV2 expects pixel values scaled to [-1, 1]."""
    arr = np.asarray(img, dtype=np.float32)
    arr = arr / 127.5 - 1.0
    return np.expand_dims(arr, axis=0)
