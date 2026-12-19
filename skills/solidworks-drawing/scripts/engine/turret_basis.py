"""将原始发放渠道与本地核准样图分开。只接受双验签名与原生文件摘要都一致的样图。"""
from pathlib import Path
from uuid import uuid4
import json
import os
from drawing_delivery import ensure,validate_archive,identity
from drawing_copies import digest


from turret_delivery import ROOT
LIBRARY=ROOT/'families'/'library'


def _folder(stamp):
    tag=stamp['drawing']
    if len(tag)!=64 or not all(c in '0123456789abcdef'for c in tag):
        raise ValueError('样图内容摘要无效')
    return LIBRARY/tag


def _pair(folder,job):
    return tuple(folder/p.name for p in job.pair)


def _valid(paths,receipt,stamp,job):
    if not receipt or receipt.get('success')is not True or not all(p.is_file()and not p.is_symlink()for p in paths):
        return False
    if (identity({k:v for k,v in receipt.items() if k!='proof'})!=receipt['proof'] or
        receipt['proof']!=stamp['evidence'] or receipt['signature']['policy']!=job.policy or
        job.policy!=stamp['policy'] or receipt['zip_sha256']!=stamp['archive'] or
        receipt['signature']['bindings']!=stamp['bindings'] or job.bindings!=stamp['bindings']):return False
    for stage in ('original','relocated'):
        r=receipt[stage]
        if (r['bindings']!=job.bindings or r['dangling'] or not r['rebuilt'] or r['sheets']!=1 or
            Path(r['drawing']).parent!=Path(r['model']).parent):return False
    if receipt['original']['model']==receipt['relocated']['model']:return False
    for item,expected in zip(paths,(stamp['drawing'],stamp['model'])):
        if receipt['signature']['content'][item.name]!=expected or digest(item)!=expected:return False
    return True


def resolve(job,stamp):
    """不要求用户保留最初交付目录。移动或改动该目录不能改写同族件工艺。"""
    where=_folder(stamp)
    if where.exists():
        if where.is_symlink()or where.resolve()!=where.absolute():return
        proof=where/'checked.json'
        if not proof.is_file()or proof.is_symlink():return
        try:
            paths=_pair(where,job)
            if _valid(paths,json.loads(proof.read_text('utf-8-sig')),stamp,job):return paths
        except (OSError,ValueError,KeyError,TypeError,AttributeError):pass
        return
    if all(p.is_file() and not p.is_symlink() for p in job.pair):
        if job.reusable() and _valid(job.pair,job.previous(),stamp,job):return job.pair


def register(job,stamp):
    """只对已验收的当前发布件执行。提取的样图不覆盖既有文件，不进入版本库。"""
    target=_folder(stamp)
    if target.exists():
        ensure(resolve(job,stamp)==_pair(target,job),'已登记样图校验失败，保留原件')
        return target
    original=job.previous() if job.reusable()else None
    ensure(_valid(job.pair,original,stamp,job),'发布物已变化，不能登记')
    LIBRARY.mkdir(parents=True,exist_ok=True)
    ensure(LIBRARY.resolve()==LIBRARY.absolute(),'核准样图目录不可重定向')
    folder=LIBRARY/('register_'+uuid4().hex)
    folder.mkdir()
    try:
        validate_archive(job.archive,job.pair,folder)
        ensure(_valid(_pair(folder,job),original,stamp,job),'解包后内容变化')
        with (folder/'checked.json').open('x',encoding='utf8')as fp:
            json.dump(original,fp,ensure_ascii=False,indent=2)
        ensure(not target.exists(),'登记已改变')
        os.rename(folder,target)
    finally:
        if folder.exists() and folder.parent==LIBRARY and not folder.is_symlink():
            for path in (*_pair(folder,job),folder/'checked.json'):path.unlink(missing_ok=True)
            folder.rmdir()
    ensure(resolve(job,stamp)==_pair(target,job),'登记核验失败')
    return target
