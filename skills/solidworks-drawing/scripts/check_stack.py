"""Check assembly stations and optional STEP trial placements from local JSON."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from dimension_evidence import check


def register(job,folder):
    from plate_register import read_groups
    from step_preflight import geometry
    spec=job['register']
    models=job.get('models')
    if (set(job)!={'models','register'} or not isinstance(spec,dict)
            or spec.get('kind')!='plate_register' or not isinstance(spec.get('plates'),list)
            or not isinstance(spec.get('id'),str) or not spec['id'].strip()
            or not isinstance(models,dict) or set(models)!={r['name'] for r in spec['plates']}
            or any(not isinstance(f,str) or not f.strip() for f in models.values())):
        raise ValueError('请核对实例、文件和分布孔清单')
    cache={}
    faces={}
    for name,file in models.items():
        path=(Path(folder)/file).resolve()
        if path not in cache:cache[path]=geometry(path)['faces']
        faces[name]=cache[path]
    return dict(read_groups(spec,faces),id=spec['id'],kind=spec['kind'])


def joint(job,folder):
    from clevis_joint import names, inspect_solids
    from step_preflight import read_solid
    models=job.get('models')
    if (set(job)!={'joint','models'} or not isinstance(models,dict) or
            set(models)!=set(names(job['joint'])) or
            any(not isinstance(f,str) or not f.strip() for f in models.values())):
        raise ValueError('给叉件和单耳各一个已按装配摆放的 STEP 文件')
    return inspect_solids(job['joint'],{k:read_solid(folder/f) for k,f in models.items()})


def seat(job,folder):
    if isinstance(job['seat'],dict) and job['seat'].get('kind')=='v_seat':
        from v_seat import inspect_solids
    elif isinstance(job['seat'],dict) and job['seat'].get('kind')=='taper_seat':
        from taper_seat import inspect_solids
    elif isinstance(job['seat'],dict) and job['seat'].get('kind')=='taper_pin':
        from taper_pin import inspect_solids
    else:
        from terminal_seat import inspect_solids
    from step_preflight import read_solid
    models=job.get('models')
    if (set(job)!={'seat','models'} or not isinstance(models,dict)
            or any(not isinstance(f,str) or not f.strip() for f in models.values())):
        raise ValueError('给定位所涉及的各装配实例指定 STEP 文件')
    return inspect_solids(job['seat'],{k:read_solid(folder/f)[0] for k,f in models.items()})


def entry(job,folder):
    from fastener_entry import names, read_groups
    from step_preflight import geometry
    models=job.get('models')
    if (set(job)!={'models','entry'} or not isinstance(models,dict) or
            set(models)!=names(job['entry']) or
            any(not isinstance(f,str) or not f.strip() for f in models.values())):
        raise ValueError('为通孔、螺纹侧和各螺钉指定已就位的 STEP 实例')
    cache={}
    bodies={}
    for key,file in models.items():
        path=(folder/file).resolve()
        if path not in cache:cache[path]=geometry(path)
        bodies[key]=cache[path]
    return read_groups(job['entry'],bodies)


def rotary(job,folder):
    from rotary_clearance import inspect_solids
    from step_preflight import read_solid
    models=job.get('models')
    if (set(job)!={'models','sweep'} or not isinstance(models,dict)
            or any(not isinstance(f,str) or not f.strip() for f in models.values())):
        raise ValueError('为每个旋转和静止实例指定装配位置的 STEP 文件')
    cache={}
    bodies={}
    for name,file in models.items():
        path=(folder/file).resolve()
        if path not in cache:cache[path]=read_solid(path)[0]
        bodies[name]=cache[path]
    return inspect_solids(job['sweep'],bodies)


def stationed(job,folder,key):
    from step_preflight import read_solid
    models=job.get('models')
    if (set(job)!={'models',key} or not isinstance(models,dict) or not models or
            any(not isinstance(f,str) or not f.strip() for f in models.values())):
        raise ValueError('每个实例给一个已处于装配位置的 STEP 文件')
    if key=='interface':
        from face_register import inspect_solids
    elif key=='ports':
        from assembly_ports import inspect_solids
    elif key=='slide':
        from slide_stroke import inspect_solids
    elif key=='shared':
        from split_bore import inspect_solids
    else:
        from section_members import inspect_solids
    return inspect_solids(job[key],{k:read_solid(folder/f)[0] for k,f in models.items()})


def solve(job,folder):
    if isinstance(job,dict) and 'opening_views' in job:
        from opening_model import solve as compare
        return compare(job,Path(folder))
    if isinstance(job,dict) and {'interface','slide','ports'}.intersection(job):
        key=next(k for k in ('interface','slide','ports') if k in job)
        result=stationed(job,Path(folder),key)
        if result['issues']:
            from drawing_triage import build
            info=dict(evidence=[dict(result)],issues=[('evidence',result['id'],result['issues'])])
            result['review']=build(({},{}),info,stage='assembly')
        return result
    if isinstance(job,dict) and 'shared' in job:return stationed(job,Path(folder),'shared')
    if isinstance(job,dict) and 'section' in job:return stationed(job,Path(folder),'section')
    if isinstance(job,dict) and 'sweep' in job:return rotary(job,Path(folder))
    if isinstance(job,dict) and 'entry' in job:return entry(job,Path(folder))
    if isinstance(job,dict) and 'seat' in job:return seat(job,Path(folder))
    if isinstance(job,dict) and 'joint' in job:return joint(job,Path(folder))
    if isinstance(job,dict) and 'register' in job:return register(job,folder)
    if not isinstance(job,dict) or set(job)-{'stack','models','axis','current','contact','keys'}:
        raise ValueError('输入字段无效')
    spec=job.get('stack')
    keys_only='stack' not in job
    if keys_only:
        if set(job)!={'models','keys','axis'}:raise ValueError('单查键连接时给 models、keys 和 axis')
    elif not isinstance(spec,dict) or spec.get('kind')!='axial_stack':
        raise ValueError('须给出轴向定位关系 stack')
    if 'models' not in job:
        if set(job)!={'stack'}:raise ValueError('实体核对须给出模型文件')
        return check(spec)
    from axial_verify import verify
    from step_preflight import read_solid
    if not keys_only:check(spec)
    if (not isinstance(job['models'],dict) or not job['models']
            or any(not isinstance(n,str) or not n.strip() for n in job['models'])
            or (not keys_only and set(job['models'])!=set(spec['parts']))
            or any(not isinstance(v,str) or not v.strip() for v in job['models'].values())):
        raise ValueError('实例名和 STEP 清单不一致')
    cache={}
    bodies={}
    for name,file in job['models'].items():
        path=(Path(folder)/file).resolve()
        if path not in cache:cache[path]=read_solid(path)[0]
        bodies[name]=cache[path]
    if keys_only:
        result,trial=dict(kind='parallel_key',issues=[]),bodies
    else:
        result,trial=verify(spec,bodies,job.get('axis'),current=job.get('current'),contact=job.get('contact',()))
        result.update(id=spec['id'],kind=spec['kind'])
    if 'keys' in job:
        from key_seats import inspect_keys
        if trial:
            rows=inspect_keys(job['keys'],trial,job.get('axis'))
            result['keys']=rows
            if keys_only:
                kinds={row['kind'] for row in rows}
                result['kind']=next(iter(kinds)) if len(kinds)==1 else 'keys'
            pending=[('evidence',r['id'],r['issues']) for r in rows if r['issues']]
            if pending:
                from drawing_triage import build
                result['review']=build(({},{}),dict(evidence=rows,issues=pending),stage='assembly')
            result['issues'].extend('key_review:'+row['id'] for row in rows if row['issues'])
        else:
            result['issues'].append('keys_need_verified_placement')
    if not keys_only:
        result['trial_available']=bool(trial) and not any(row['issues'] for row in result.get('keys',[]))
    return result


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
    return int(bool(out['issues']))


if __name__=='__main__':
    raise SystemExit(main())
