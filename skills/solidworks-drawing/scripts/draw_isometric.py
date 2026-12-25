"""Build a local isometric or cabinet drawing exercise from one STEP body. No CAD writes."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from isometric_study import render
from step_preflight import read_solid


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('part',type=Path)
    cli.add_argument('plan',type=Path)
    cli.add_argument('output',type=Path)
    opts=cli.parse_args()
    try:
        if opts.output.suffix.lower()!='.svg':raise ValueError('输出为本地新建的 SVG 练习图')
        plan=json.loads(opts.plan.read_text('utf-8-sig'))
        solid=read_solid(opts.part)[0]
        ink,info=render(solid,plan)
        with opts.output.open('x',encoding='utf8') as stream:stream.write(ink)
    except (OSError,ImportError,ValueError,RuntimeError,KeyError,TypeError,OverflowError) as e:
        cli.error(str(e))
    print(json.dumps(info,ensure_ascii=False,allow_nan=False))


if __name__=='__main__':main()
