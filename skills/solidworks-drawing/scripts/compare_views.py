"""Find the most informative spans to inspect in competing STEP projections."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from projection_choices import locate, _settings


def _scans(table,folder,views):
    from projection_ink import Source
    import numpy as np
    from PIL import Image
    if not isinstance(table,dict) or not table or set(table)-set(views):
        raise ValueError('须按视图分别指定已给区域的本地图像')
    readers={}
    for v,spec in table.items():
        if (not isinstance(spec,dict) or not {'file','anchors','thin_px'}<=set(spec)
                or set(spec)-{'file','anchors','thin_px','threshold'}):
            raise ValueError('给出图像路径、标定点和细线像素宽度')
        path=Path(folder)/spec['file']
        with Image.open(path,formats=['PNG','JPEG','BMP','TIFF']) as im:
            if im.mode in ('RGBA','LA') or 'transparency' in im.info:
                bg=Image.new('RGBA',im.size,'white')
                im=Image.alpha_composite(bg,im.convert('RGBA'))
            readers[v]=Source(np.asarray(im.convert('L')),spec['anchors'],
                              spec['thin_px'],spec.get('threshold',165))
    return readers


def solve(job,folder):
    if not isinstance(job,dict) or set(job)-{'models','views','minimum_mm','method','scans'}:
        raise ValueError('需要备选实体和基本视图')
    minimum=job.get('minimum_mm',2.)
    views=job.get('views')
    _settings(views,minimum)
    models=job.get('models')
    if (not isinstance(models,dict) or not models
            or any(not isinstance(s,str) or not s.strip() for pair in models.items() for s in pair)):
        raise ValueError('须给出每个候选结构的名称和 STEP 路径')
    from step_preflight import read_solid
    bodies={}
    for name,file in models.items():
        bodies[name]=read_solid((Path(folder)/file).resolve())[0]
    sources=_scans(job['scans'],folder,views) if 'scans' in job else None
    return locate(bodies,views,minimum,method=job.get('method'),sources=sources)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    opts=cli.parse_args()
    try:
        job=json.loads(opts.file.read_text('utf-8-sig'))
        out=solve(job,opts.file.parent)
    except (OSError,ImportError,ValueError,RuntimeError,KeyError,TypeError,OverflowError) as e:
        cli.error(str(e))
    print(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
    return int(out['selected'] is None)


if __name__=='__main__':
    raise SystemExit(main())
