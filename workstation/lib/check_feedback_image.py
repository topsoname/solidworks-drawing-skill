"""Validate untrusted image bytes without using a file path or running CAD."""
import sys
import warnings
from io import BytesIO
from PIL import Image

Image.MAX_IMAGE_PIXELS = int(sys.argv[1])
warnings.simplefilter('error', Image.DecompressionBombWarning)
try:
    raw = sys.stdin.buffer.read()
    formats = ('PNG', 'JPEG', 'WEBP')
    with Image.open(BytesIO(raw), formats=formats) as im:
        fmt, width, height = im.format, im.width, im.height
        if not 0 < width * height <= Image.MAX_IMAGE_PIXELS or max(width, height) > 16384:
            raise ValueError('size')
        if getattr(im, 'n_frames', 1) != 1:
            raise ValueError('animation')
        im.verify()
    with Image.open(BytesIO(raw), formats=formats) as im:
        im.load()
    print({'PNG':'image/png','JPEG':'image/jpeg','WEBP':'image/webp'}[fmt])
except Exception:
    sys.exit(2)
