"""工作副本及已验证关联的登记。原档只读，登记按文件内容区分，禁止跨零件沿用。"""
from hashlib import sha256
import json
import os
import stat
from pathlib import Path
from association_guard import require


def digest(path):
    hasher=sha256()
    with Path(path).open('rb') as src:
        for section in iter(lambda:src.read(1024*1024),b''):
            hasher.update(section)
    return hasher.hexdigest()


class DrawingCopies:
    """仅为调度器创建的本次新副本提供写入许可。正式图纸只登记结果。"""
    def __init__(self,sw,work,model,store,pid):
        self.sw=sw
        self.work=Path(work).resolve(strict=True)
        self.model=Path(model).resolve(strict=True)
        self.store=Path(store)
        self.pid=int(pid)
        self.enrolled={}
        self.part_hash=digest(self.model)
        require(self.pid>0 and self.model.parent==self.work,'工作副本目录与当前模型不匹配')
        self.guard()

    def guard(self):
        require(self.sw.GetProcessID==self.pid and self.sw.RevisionNumber.startswith('29.'),
                'SOLIDWORKS 调度会话已切换')

    def key(self,path):
        return self.store/self.part_hash/(digest(path)+'.json')

    def published(self,path):
        f=self.key(path)
        if not f.is_file():return None
        item=json.loads(f.read_text(encoding='utf8'))
        require(item['model']==self.part_hash and item['drawing']==f.stem,'登记文件与当前图纸不匹配')
        return item['reference']

    def publish(self,path,part,approved):
        path=Path(path).resolve(strict=True);part=Path(part).resolve(strict=True)
        require(path.suffix.lower()=='.slddrw' and path.parent==part.parent and
                part.name==self.model.name and digest(part)==self.part_hash,'图纸与模型须同目录且版本一致')
        require(approved.get('version')==1 and approved.get('records') and approved.get('views')
                and all(v[1]==part.name for v in approved['views'].values()),'参照记录无效')
        f=self.key(path)
        f.parent.mkdir(parents=True,exist_ok=True)
        tmp=f.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(model=self.part_hash,drawing=f.stem,reference=approved),
                                  ensure_ascii=False,separators=(',',':')),encoding='utf8')
        os.replace(tmp,f)

    def new(self,stage,source,create):
        """工作路径先验证为空，创建完成后验证调度实例、保存位置、同目录引用。"""
        self.guard()
        require(isinstance(stage,str) and stage and all(c.isalnum() or c in '_-' for c in stage),
                '副本名只能使用字母、数字、连字符或下划线')
        target=self.work/(stage+'.SLDDRW')
        original=Path(source).resolve(strict=True)
        require(original.suffix.lower()=='.slddrw' and not os.path.lexists(target)
                and original!=target,'必须创建新的工程图副本')
        require(digest(self.model)==self.part_hash,'模型发生变化，请重新读取特征及工艺')
        reference=self.published(original)
        obj=create()
        actual=Path(obj.GetPathName)
        require(actual==target and target.resolve(strict=True)==target and not target.is_symlink()
                and target.stat().st_nlink==1 and not target.samefile(original),'禁止原档或链接写入')
        self.enrolled[target]=reference
        self.require_copy(obj)
        return obj

    def require_copy(self,m):
        self.guard()
        path=Path(m.GetPathName)
        require(path in self.enrolled and path.parent==self.work and not m.IsOpenedReadOnly
                and path.resolve(strict=True)==path and path.stat().st_nlink==1
                and not getattr(path.stat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT,
                '自动处理仅允许本次调度创建的可写副本')

    def source(self,m):
        self.require_copy(m)
        return self.enrolled[Path(m.GetPathName)]
