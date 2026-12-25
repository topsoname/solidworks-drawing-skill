"""Illustrate a declared disassembly order or a quadrant cut of registered STEP instances."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from exploded_study import render
from step_preflight import read_solid


def solve(data,folder):
    if not isinstance(data,dict) or set(data)!={'models','plan'} or not isinstance(data['models'],dict):
        raise ValueError('列出模型清单和分解或剖切方案')
    cache={}
    models={}
    for key,name in data['models'].items():
        if not isinstance(name,str) or not name.strip():raise ValueError('需要 STEP 文件的本地路径')
        path=(folder/name).resolve()
        if path not in cache:cache[path]=read_solid(path)[0]
        models[key]=cache[path]
    plan=data['plan']
    if isinstance(plan,dict) and 'pivot' in plan:
        from assembly_quarter import render as quarter
        return quarter(models,plan)
    return render(models,plan)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    cli.add_argument('output',type=Path)
    opts=cli.parse_args()
    try:
        if opts.output.suffix.lower()!='.svg':raise ValueError('请新建本地 SVG 练习图')
        job=json.loads(opts.file.read_text('utf-8-sig'))
        drawing,info=solve(job,opts.file.parent)
        with opts.output.open('x',encoding='utf8') as f:f.write(drawing)
    except (ValueError,KeyError,OverflowError,RuntimeError,IndexError,TypeError,ImportError,OSError) as e:
        cli.error(str(e))
    print(json.dumps(info,ensure_ascii=False,allow_nan=False))
    return int(bool(info['issues']))


if __name__=='__main__':
    raise SystemExit(main())
