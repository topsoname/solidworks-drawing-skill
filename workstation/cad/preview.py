"""Convert only the portal's own SOLIDWORKS viewport captures to browser previews."""
import sys
from pathlib import Path
from PIL import Image, ImageChops

for folder in sys.argv[1:]:
    root = Path(folder).resolve(strict=True)
    for path in root.glob('page-*.bmp'):
        with Image.open(path,formats=['BMP']) as src:
            im = src.convert('RGB')
        if im.width < 1200 or im.height < 900:
            raise ValueError('图纸显示分辨率不足')
        grayscale=im.convert('L')
        ink = grayscale.point(lambda v: 255 if v < 110 else 0)
        if ink.histogram()[255] < 2500:
            raise ValueError('原生视图空白或未完整加载')
        bbox = ink.getbbox()
        if bbox and bbox[2]-bbox[0] > 500 and bbox[3]-bbox[1] > 500:
            l,t,r,b=bbox
            im=im.crop((max(0,l-36),max(0,t-36),min(im.width,r+36),min(im.height,b+36)))
        im.save(path.with_suffix('.png'),compress_level=4)
        path.unlink()
