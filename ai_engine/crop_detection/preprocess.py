"""Image preprocessing for the leaf health check: fix phone-camera rotation, convert to RGB, resize to 224x224.
(Scaling pixels to -1..1 for MobileNetV2 happens inside the saved model.)"""
from PIL import Image, ImageOps

IMG_SIZE = (224, 224)


def load_image(path_or_file):
    img = Image.open(path_or_file)
    img = ImageOps.exif_transpose(img)          # photos taken on phones are often stored rotated
    return img.convert("RGB").resize(IMG_SIZE, Image.BILINEAR)
