from PIL import Image


def load_image(file_path):
    return Image.open(file_path)
# to config later: support multi-page PDFs, convert to images if needed, etc.