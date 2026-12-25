"""Seal first answers before consulting a solution. Review local attempts in time order."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from unicodedata import normalize

_DOMAINS=('item','view','drawing')
_MODES=('unseen','hint','variant','repeat','rework','archive')
_FORMAT='first-answers-v1'


def _text(v):
    if not isinstance(v,str) or not v.strip():
        raise ValueError('须给出非空文字')
    return v.strip()


def _compact(v):
    # Do not casefold, discard signs or merge two numbers separated by a space.
    value=normalize('NFC',_text(v))
    value=re.sub(r'\s+',' ',value).translate(str.maketrans('，（）：；。',',():;.'))
    return re.sub(r'(?<=[\u3400-\u9fff]) | (?=[\u3400-\u9fff])','',value)


def _dump(v):
    return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=False)


def _fingerprint(v):
    return sha256(_dump(v).encode('utf-8')).hexdigest()


def _digest(path):
    sha=sha256()
    used=False
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            sha.update(chunk)
            used=True
    if not used:raise ValueError('题面文件为空')
    return sha.hexdigest()


def sources(paths,history,remember=False):
    """Compare unopened question files, including aliases in one download.

    A match is conclusive. A miss still requires checking the question and
    the drawing for reposts, altered scans and nearby variants.
    """
    directory=Path(history)
    if remember:directory.mkdir(parents=True,exist_ok=True)
    if not directory.is_dir():raise ValueError('先用 remember 登记已见题面文件，或创建空的本地记录目录')
    seen={}
    rows=[]
    for path in paths:
        digest=_digest(path)
        name=Path(path).name
        record=directory/(digest+'.json')
        row=dict(file=name,sha256=digest,status='check_content')
        if digest in seen:
            row.update(status='same_batch',match=seen[digest])
        elif record.exists():
            data=_load(record)
            if data.get('sha256')!=digest:raise ValueError('题面记录与内容指纹不符')
            row.update(status='known',match=_text(data['file']))
        elif remember:
            with record.open('x',encoding='utf-8') as stream:
                stream.write(_dump(dict(file=name,sha256=digest))+'\n')
            row['status']='recorded'
        seen.setdefault(digest,row.get('match',name))
        rows.append(row)
    return rows


def _prior(rows,source):
    if not isinstance(rows,list):raise ValueError('需要首答清单')
    return [dict(r,mode='repeat') if r.get('mode')=='unseen' and source['status']=='known'
            else r for r in rows]


def _choices(spec):
    if 'accepted' in spec:
        # Several alternatives individually granted credit by the examiner.
        # A single multi-select answer remains a single value under "answer".
        values=spec['accepted']
        if (not isinstance(values,list) or len(values)<2 or 'answer'in spec or 'edition'in spec
                or any(v is None for v in values) or len(set(map(_dump,values)))!=len(values)):
            raise ValueError('可单独得分的备选答案须互不相同，与多选题及版本修订分开')
        _text(spec.get('publication'))
        return tuple(sorted(map(_dump,values)))
    if 'publication'in spec:raise ValueError('核对多解公告及可接受答案')
    if spec.get('answer') is not None:return (_dump(spec['answer']),)
    if 'hold'not in spec:raise ValueError('缺答案时需注明原因')
    return ()


def _pair():
    import sys
    engine=str(Path(__file__).resolve().parent/'engine')
    if engine not in sys.path:sys.path.insert(0,engine)
    import projection_pair
    return projection_pair


def _scales():
    import sys
    engine=str(Path(__file__).resolve().parent/'engine')
    if engine not in sys.path:sys.path.insert(0,engine)
    import drawing_scale
    return drawing_scale


def _remember_shapes(saved,history,write=False):
    """No sketches or question text in history, only normalised input hashes."""
    for row in saved['attempts']:
        tag='scale' if 'scale_shape' in row else 'pair'
        token=row.get(tag+'_shape')
        if not token:continue
        dest=Path(history)/(tag+'-'+token+'.json')
        if dest.exists():
            if _load(dest)!={tag:token}:raise ValueError('题型历史记录不完整')
            if not write and row['mode']=='unseen':row['mode']='repeat'
        elif write:
            with dest.open('x',encoding='utf-8') as file:file.write(_dump({tag:token})+'\n')
    if not write:saved['checksum']=_fingerprint(saved['attempts'])


def first(rows):
    """Take only the question and first attempt. Do not store copyrighted prompts."""
    result=[]
    seen=set()
    if not isinstance(rows,list) or not rows:
        raise ValueError('需要首答清单')
    for r in rows:
        if not isinstance(r,dict) or set(r)-{'id','question','kind','mode','answer','family','figure','context','projection_pair','scale_task'}:
            raise ValueError('首答不得含参考答案、解析或其他字段')
        name=_text(r.get('id'))
        kind=r.get('kind')
        if name in seen or kind not in _DOMAINS or r.get('mode') not in _MODES or 'answer' not in r:
            raise ValueError('核对题号、题型、接触情况和首答')
        seen.add(name)
        # A figure ID identifies the actual input geometry, not an answer page.
        fig=_text(r['figure']) if 'figure' in r else None
        if kind!='item' and not fig:
            raise ValueError('作图题须给出题图指纹或唯一图号')
        base=(kind,_compact(r['question']),fig,_compact(r['context']) if 'context' in r else '')
        out=dict(id=name,kind=kind,mode=r['mode'],problem=_fingerprint(base),answer=r['answer'])
        if 'scale_task' in r:
            if kind!='item':raise ValueError('比例选择仅适用于读图单选题')
            task=r['scale_task']
            out.update(scale_task=task,scale_shape=_fingerprint(('scale',_scales().family(task))))
        if 'projection_pair' in r:
            if kind!='view':raise ValueError('配对投影仅用于补视图题')
            spec=r['projection_pair']
            out.update(projection_pair=spec,pair_shape=_fingerprint(_pair().family(spec)))
        if 'family' in r:
            out['family']=_fingerprint((kind,_text(r['family'])))
        result.append(out)
    return dict(format=_FORMAT,attempts=result,checksum=_fingerprint(result))


def _edition(v):
    """A verified clause comparison is supplied by the reviewer, never inferred from a date."""
    import sys
    engine=str(Path(__file__).resolve().parent/'engine')
    if engine not in sys.path:sys.path.insert(0,engine)
    from standard_editions import resolve
    if not isinstance(v,dict) or set(v)!={'old','current','old_clause','current_clause','reason','answer'}:
        return False
    if any(not isinstance(v[k],str) or not v[k].strip() for k in v if k!='answer'):
        return False
    old=resolve(v['old'])
    current=resolve(v['current'])
    return (old['status']=='superseded' and current['status']=='current_in_snapshot'
            and any(x['edition']==v['current'] for x in old['records'])
            and v['answer'] is not None)


def grade(packs,keys):
    """Exact contradictions affect all copies, even if a later key agrees with the first answer."""
    grouped=defaultdict(list)
    records={}
    first_seen={}
    if not isinstance(keys,dict):
        raise ValueError('按编号给出解答')
    for batch in packs:
        if (batch.get('format')!=_FORMAT or not batch.get('attempts') or
                batch.get('checksum')!=_fingerprint(batch['attempts'])):
            raise ValueError('首答文件缺失或已变动')
        for row in batch['attempts']:
            name=row['id']
            if name in records:raise ValueError('题号重复，批次之间需有唯一编号')
            records[name]=row
            grouped[row['problem']].append(name)
    if set(keys)-set(records):raise ValueError('解答中存在未登记的题号')
    by_problem={}
    key_sources={}
    for key,names in grouped.items():
        values=defaultdict(list)
        flags=[]
        for name in names:
            if 'projection_pair' in records[name]:
                problems=_pair().evaluate(records[name]['projection_pair'])['issues']
                flags.extend([name,why] for why in problems)
            if name not in keys:continue
            spec=keys[name]
            if not isinstance(spec,dict) or set(spec)-{'answer','hold','edition','accepted','publication','prior','key_given'}:
                raise ValueError('请核对公告、既往来源、答案、待核原因及条款复核')
            if 'key_given' in spec:
                prompt=records[name].get('projection_pair')
                if not prompt:raise ValueError('首答未登记已知视图，不能事后补题面')
                evidence=_pair().compare_source(prompt,spec['key_given'])
                key_sources[name]=evidence
                if not evidence['matches']:
                    flags.append([name,evidence['reason']])
            if 'scale_task' in records[name] and 'answer' in spec:
                row=_scales().evaluate(dict(records[name]['scale_task'],published=spec['answer']))
                key_sources[name]=row
                flags.extend([name,why] for why in row['issues'])
            if 'hold' in spec:flags.append([name,_text(spec['hold'])])
            valid=_choices(spec)
            if valid:values[valid].append(name)
        by_problem[key]=(list(values.values()) if len(values)>1 else [],flags)
    counts={k:dict(fresh=0,correct=0,wrong=0,unresolved=0,edition=0,other=0) for k in _DOMAINS}
    rows=[]
    queue={}
    for name,a in records.items():
        tokens=[a['problem']]
        if 'family' in a:tokens.append(a['family'])
        if 'pair_shape' in a:tokens.append(a['pair_shape'])
        if 'scale_shape' in a:tokens.append(a['scale_shape'])
        prev=next((first_seen[t] for t in tokens if t in first_seen),None)
        for t in tokens:first_seen.setdefault(t,prev or name)
        conflict,flags=by_problem[a['problem']]
        spec=keys.get(name,{})
        rec=dict(id=name,kind=a['kind'],mode=a['mode'],fresh=prev is None and a['mode']=='unseen')
        if name in key_sources:rec['input_check']=key_sources[name]
        if prev:rec['related']=prev
        if 'prior' in spec:
            rec.update(prior=_text(spec['prior']),fresh=False)
        if conflict:
            rec.update(reason='conflicting_keys',conflicts=conflict)
        elif flags:rec.update(reason='review_requested',holds=flags)
        elif 'accepted' in spec:
            rec.update(accepted=spec['accepted'],publication=spec['publication'])
        elif 'answer' not in spec:rec.update(reason='missing_key')
        elif 'edition' in spec:
            v=spec['edition']
            if not _edition(v) or _dump(spec['answer'])==_dump(v['answer']):
                rec.update(reason='verify_clauses')
            else:
                rec.update(edition=v,expected=v['answer'])
        else:rec.update(expected=spec['answer'])
        if 'reason' in rec:state='unresolved'
        else:
            valid=_choices(rec) if 'accepted' in rec else (_dump(rec['expected']),)
            state='correct' if _dump(a['answer']) in valid else 'wrong'
        rec.update(status=state,answer=a['answer'])
        if 'answer' in spec:rec['key']=spec['answer']
        rows.append(rec)
        if state!='correct':
            queue.setdefault((a['problem'],rec.get('reason',state)),name)
        stat=counts[a['kind']]
        if rec['fresh']:
            stat['fresh']+=1
            stat[state]+=1
            if state=='correct' and 'edition' in rec:stat['edition']+=1
        else:stat['other']+=1
    for stat in counts.values():
        n=stat['correct']+stat['wrong']
        stat.update(scored=n,accuracy=stat['correct']/n if n else None,
                    coverage=n/stat['fresh'] if stat['fresh'] else None)
    return dict(counts=counts,results=rows,review=list(queue.values()))


def _load(filename):
    return json.loads(Path(filename).read_text(encoding='utf-8-sig'))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cmd=cli.add_subparsers(dest='command',required=True)
    for command in ('probe','remember'):
        p=cmd.add_parser(command)
        p.add_argument('files',nargs='+')
        p.add_argument('--history',required=True)
    a=cmd.add_parser('first')
    a.add_argument('input')
    a.add_argument('output')
    a.add_argument('--source')
    a.add_argument('--history')
    b=cmd.add_parser('score')
    b.add_argument('attempts',nargs='+')
    b.add_argument('--keys',required=True)
    b.add_argument('--out')
    args=cli.parse_args()
    if args.command in ('probe','remember'):
        info=sources(args.files,args.history,args.command=='remember')
        print(_dump(info))
        return
    if args.command=='first':
        if bool(args.source)!=bool(args.history):cli.error('--source 与 --history 须一起给出')
        inputs=_load(args.input)
        if args.source:
            match=sources([args.source],args.history)[0]
            inputs=_prior(inputs,match)
        saved=first(inputs)
        if args.source:_remember_shapes(saved,args.history)
        with Path(args.output).open('x',encoding='utf-8') as f:
            f.write(_dump(saved)+'\n')
        if args.source:
            sources([args.source],args.history,True)
            _remember_shapes(saved,args.history,True)
        print(saved['checksum'])
    else:
        result=grade([_load(p) for p in args.attempts],_load(args.keys))
        if args.out:
            with Path(args.out).open('x',encoding='utf-8') as f:
                f.write(_dump(result)+'\n')
        print(_dump(result['counts'] if args.out else result))


if __name__=='__main__':
    main()
