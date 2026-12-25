"""Read a horizontal projection mark and directly aligned views on a local image."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from projection_scan import read


def inspect_image(path,plan):
    from PIL import Image
    if not isinstance(plan,dict) or set(plan)-{'targets','box','method','threshold',
                                                'resolution','minimum_radius','slot_face','radial_port','print_spans'}:
        raise ValueError('图纸识别参数有误')
    with Image.open(path,formats=['PNG','JPEG','BMP','TIFF','WEBP']) as src:
        if getattr(src,'n_frames',1)!=1:
            raise ValueError('请选择单张图纸')
        if 'A' in src.getbands() or 'transparency' in src.info:
            pic=src.convert('RGBA')
            bg=Image.new('L',src.size,255)
            bg.paste(pic.convert('L'),mask=pic.getchannel('A'))
        else:bg=src.convert('L')
        if 'print_spans' in plan:
            from print_strokes import read as measure
            if len(plan)!=1:raise ValueError('练习量图须与标记识别分开')
            return measure(bg,plan['print_spans'])
        if 'radial_port' in plan:
            from radial_port import read as read_port
            options=plan['radial_port']
            if len(plan)!=1 or not isinstance(options,dict) or not {'method','hidden'}<=options.keys():
                raise ValueError('单独指定横孔两视图、投影制式和隐线显示情况')
            return read_port(bg,**options)
        if 'slot_face' in plan:
            from slotted_face import read as read_slot
            options=plan['slot_face']
            if len(plan)!=1 or not isinstance(options,dict) or 'opening' not in options:
                raise ValueError('单独指定槽所在矩形端面和开口方向')
            return read_slot(bg,**options)
        return read(bg,**plan)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('image',type=Path)
    ap.add_argument('--plan',type=Path)
    args=ap.parse_args()
    try:
        job=json.loads(args.plan.read_text('utf-8-sig')) if args.plan else {}
        out=inspect_image(args.image,job)
    except (OSError,ImportError,ValueError,RuntimeError,KeyError,TypeError,OverflowError) as e:
        ap.error(str(e))
    print(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
    return int(bool(out['issues']))


if __name__=='__main__':
    raise SystemExit(main())
