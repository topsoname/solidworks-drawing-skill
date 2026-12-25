"""Solve a registered projection exercise and optionally draw its construction."""
import argparse,json,sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))


def solve(job):
    if not isinstance(job,dict):raise ValueError('请给成对投影及所求量')
    if job.get('kind')=='pipe_route':
        from pipe_routes import evaluate
        from pipe_sheet import render
        row=evaluate(job)
        return row,render(job,row)
    if job.get('kind')=='fold_axis':
        from projection_fold import evaluate
        from projector_folds import render
        row=evaluate(job)
        return row,render(job,row)
    if job.get('kind')=='plane_projection':
        from plane_projection import evaluate,diagram
        row=evaluate(job)
        return row,diagram(job,row)
    if job.get('kind')=='projection_distance':
        from projection_distance import evaluate
        from projector_sheet import minimum
        row=evaluate(job)
        return row,minimum(job,row)
    raise ValueError('请指定投影作图任务')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--sheet',type=Path)
    opts=parser.parse_args()
    try:
        if opts.sheet and opts.sheet.suffix.lower()!='.svg':
            raise ValueError('练习图仅写入新的 SVG 文件')
        row,ink=solve(json.loads(opts.file.read_text('utf-8-sig')))
        record=json.dumps(row,indent=2,ensure_ascii=False,allow_nan=False)
        if opts.sheet and ink:
            with opts.sheet.open('x',encoding='utf8') as stream:stream.write(ink)
        print(record)
        return int(bool(row['issues']))
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as error:
        parser.error(str(error))


if __name__=='__main__':raise SystemExit(main())
