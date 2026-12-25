"""原生工程图交付。只对最终输出进行异目录试开，完全不变的已验证交付可直接复用。"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile
from tempfile import TemporaryDirectory
from datetime import datetime,timezone
from hashlib import sha256
from uuid import uuid4
from contextlib import contextmanager
import json
import os
import shutil

from drawing_copies import digest


class DeliveryError(RuntimeError):
    pass


def ensure(ok,message):
    if not ok:raise DeliveryError(message)


def identity(data):
    return sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,
                             separators=(',',':')).encode('utf8')).hexdigest()


def policy_fingerprint(files,settings):
    """包含生效规则、代码、模板、宿主和本次标注意图。不能只凭图号或文件日期跳过。"""
    return identity({'files':[(Path(f).name,digest(f))for f in files], 'settings':settings})


def contents(drawing,model):
    return {p.name:digest(p) for p in (drawing,model)}


def validate_archive(archive, pair, output=None):
    """按预期名称仅取出两个文件，拒绝路径注入、多余条目和同名条目。"""
    paths={p.name:p for p in pair}
    results={}
    try:
        with ZipFile(archive,'r') as z:
            ensure(sorted(z.namelist())==sorted(paths),'压缩包的文件名、数量或目录不符')
            for name,p in paths.items():
                info=z.getinfo(name)
                ensure(info.file_size==p.stat().st_size,'压缩包与交付文件大小不一致')
                h=sha256()
                out=None
                if output is not None:
                    path=Path(output)/name
                    ensure(path.parent==Path(output) and not path.exists(),'异目录已有同名文件')
                    out=path.open('xb')
                try:
                    with z.open(info,'r')as src:
                        for buf in iter(lambda:src.read(1024*1024),b''):
                            h.update(buf)
                            if out:out.write(buf)
                finally:
                    if out:out.close()
                results[name]=h.hexdigest()
        return results
    except (BadZipFile,OSError,RuntimeError) as ex:
        raise DeliveryError('无法核实交付包 '+str(ex)) from ex


@contextmanager
def exclusive(record):
    name=record.with_suffix('.lock')
    try:
        lock=name.open('x',encoding='utf8')
    except FileExistsError as ex:
        raise DeliveryError('当前输出已有交付任务，不能同时写入') from ex
    try:
        with lock:
            lock.write(str(os.getpid()))
        yield
    finally:
        name.unlink(missing_ok=True)


class Delivery:
    """自动保存后验收和打包的单一入口。probe 必须在同一独立桌面内执行并关闭自己打开的图纸。"""
    version=1
    def __init__(self,drawing,model,archive,cache,scratch,*,policy,bindings,sheets=1):
        self.drawing=Path(drawing).absolute()
        self.model=Path(model).absolute()
        self.pair=(self.drawing,self.model)
        self.archive=Path(archive).absolute()
        self.cache=Path(cache).absolute()
        self.scratch=Path(scratch).absolute()
        self.policy=policy
        self.bindings=bindings
        self.sheets=sheets
        ensure(len(policy)==64 and bindings>0 and sheets>0,'缺少本次规则和绑定记录')
        ensure(self.drawing.suffix.lower()=='.slddrw' and self.model.suffix.lower()=='.sldprt'
               and self.archive.suffix.lower()=='.zip','需要 SLDDRW、SLDPRT 与 ZIP 路径')
        ensure(self.drawing.parent==self.model.parent,'原生图纸和模型必须放在同一目录')
        ensure(self.scratch!=self.drawing.parent and self.cache!=self.drawing.parent,'临时文件不得混入交付目录')
        self.record=self.cache/(identity([str(p)for p in (*self.pair,self.archive)])+'.json')

    def signature(self):
        ensure(all(p.is_file() and not p.is_symlink() for p in self.pair),'交付目录缺少实际图纸或零件文件')
        return dict(version=self.version,paths=[str(p)for p in (*self.pair,self.archive)],
                    content=contents(*self.pair),policy=self.policy,
                    bindings=self.bindings,sheets=self.sheets)

    def previous(self):
        try:
            entry=json.loads(self.record.read_text(encoding='utf8'))
            if not isinstance(entry,dict) or entry.get('success') is not True:return
            if entry.get('proof')!=identity({k:v for k,v in entry.items()if k!='proof'}):return
            return entry
        except (OSError,UnicodeError,ValueError,TypeError):return

    def reusable(self,signature=None):
        if not self.archive.is_file() or self.archive.is_symlink():return
        old=self.previous()
        if old is None or not (old.get('original') and old.get('relocated')):return
        if old['signature']!=(signature or self.signature()):return
        if old['zip_sha256']!=digest(self.archive):return
        return dict(old,cached=True)

    def check_copy(self,probe,d,m,portable):
        expected=dict(bindings=self.bindings,sheets=self.sheets,rebuilt=True,
                      dangling=0,model=str(m.resolve()),drawing=str(d.resolve()))
        proof=probe(d,m,portable)
        ensure(isinstance(proof,dict) and all(proof.get(k)==v for k,v in expected.items()),
               ('异目录' if portable else '交付目录')+'重建、页数、实际引用或绑定结果不符合要求')
        return dict(expected)

    def run(self,probe,*,force=False):
        """相同输入不启动 CAD。首次或变化时验证原件和异目录副本，全部通过才发布压缩包及成功凭证。"""
        self.cache.mkdir(parents=True,exist_ok=True)
        with exclusive(self.record):
            sig=self.signature()
            done=None if force else self.reusable(sig)
            if done:return done
            ensure(probe is not None,'文件或规则已变，需要在调度实例中重新运行交付验证')
            self.scratch.mkdir(parents=True,exist_ok=True)
            self.archive.parent.mkdir(parents=True,exist_ok=True)
            ensure(not self.archive.is_symlink(),'不能对符号链接写入交付包')
            old=self.previous()
            initial=digest(self.archive) if self.archive.is_file() else None
            create=initial is None
            if initial is not None:
                try:
                    create=validate_archive(self.archive,self.pair)!=sig['content']
                except DeliveryError:
                    create=True
                if create:
                    ensure(old and old['zip_sha256']==initial,'保留外部修改或来源未知的同名压缩包，请使用新的交付文件名')
            first=self.check_copy(probe,*self.pair,False)
            ensure(self.signature()==sig,'试开时交付源文件发生改变')
            candidate=self.archive.with_name('.'+uuid4().hex+'.tmp') if create else self.archive
            try:
                if create:
                    with ZipFile(candidate,'x',ZIP_DEFLATED,compresslevel=6) as z:
                        for p in self.pair:z.write(p,p.name)
                checksum=digest(candidate)
                with TemporaryDirectory(prefix='portable_',dir=self.scratch) as td:
                    out=Path(td)
                    ensure(out.resolve().parent==self.scratch.resolve() and
                           out.resolve()!=self.drawing.parent.resolve(),'解压验证目录有误')
                    ensure(validate_archive(candidate,self.pair,out)==sig['content'],'解压文件内容不一致')
                    portable=[out/p.name for p in self.pair]
                    second=self.check_copy(probe,*portable,True)
                    ensure(contents(*portable)==sig['content'],'异目录试开改动了文件')
                ensure(self.signature()==sig and digest(candidate)==checksum,'验证期间有文件变化')
                if create:
                    ensure((digest(self.archive) if self.archive.exists() else None)==initial,'打包期间同名文件发生变化')
                    if initial is not None:
                        # 只替换由本流程成功生成并且内容未动的上次交付，保留其原始包。
                        history=self.cache/'versions'
                        history.mkdir(exist_ok=True)
                        prior=history/(initial+'.zip')
                        if not prior.exists():
                            with self.archive.open('rb')as src,prior.open('xb')as dest:shutil.copyfileobj(src,dest)
                        ensure(digest(prior)==initial and digest(self.archive)==initial,'历史压缩包校验失败')
                        os.replace(candidate,self.archive)
                    else:
                        # 同目录建立新路径，已经存在时不覆盖。
                        os.link(candidate,self.archive)
                ensure(digest(self.archive)==checksum,'交付压缩包校验失败')
                record=dict(success=True,signature=sig,zip_sha256=checksum,original=first,relocated=second,
                            time=datetime.now(timezone.utc).isoformat())
                record['proof']=identity(record)
                temp=self.record.with_suffix('.'+uuid4().hex+'.tmp')
                try:
                    temp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
                    os.replace(temp,self.record)
                finally:
                    temp.unlink(missing_ok=True)
                return dict(record,cached=False)
            finally:
                if create:candidate.unlink(missing_ok=True)
