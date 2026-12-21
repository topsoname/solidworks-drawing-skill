"""原生零件出图前的内容缓存。仅登记 ReleaseWorkflow 已验收的原位文件。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from uuid import uuid4


class CacheError(RuntimeError):
    """输入已改变、验收不完整或已有登记冲突。"""


def _check(condition, message):
    if not condition:
        raise CacheError(message)


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(',', ':')).encode('utf8')


def _key(obj):
    return sha256(_json(obj)).hexdigest()


def _path(path):
    return Path(os.path.abspath(path))


def _regular(path, suffix=None):
    # 禁止用链接把已登记的路径重定向至另一件零件或另一份结果。
    _check(not path.is_symlink() and path.resolve(strict=True) == path and path.is_file(),
           f'需要实际文件：{path}')
    if suffix:
        _check(path.suffix.lower() == suffix, f'需要 {suffix} 文件：{path}')
    return path


def _stamp(info):
    # Windows 的 fstat 与 stat 对 ctime 的含义可能不同。
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _read(path, *, json_file=False):
    """流式计算文件哈希，读取过程中发生原地改写或替换即失效。"""
    _regular(path)
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        _check(stat.S_ISREG(before.st_mode) and before.st_size > 0, f'无有效内容：{path}')
        if json_file:
            _check(before.st_size <= 16 * 1024 * 1024, '验收记录或缓存索引过大')
            raw = stream.read()
            value = sha256(raw).hexdigest(), json.loads(raw.decode('utf-8-sig'))
        else:
            h = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(chunk)
            value = h.hexdigest()
        after = os.fstat(stream.fileno())
        _check(before.st_ctime_ns == after.st_ctime_ns
               and _stamp(before) == _stamp(after) == _stamp(path.stat()),
               f'读取期间文件已改变：{path}')
    return value


def _paths(files):
    if isinstance(files, (str, os.PathLike)):
        files = [files]
    return tuple(sorted({_path(p) for p in files}, key=str))


def _proof(record):
    return _key({k: v for k, v in record.items() if k != 'proof'})


def _verified(record, drawing, model, release_policy):
    """检查原目录和异目录验收，绝不凭成功标记或单个文件名命中。"""
    _check(isinstance(record, dict) and record.get('success') is True
           and record.get('proof') == _proof(record), '验收记录不完整或已改变')
    sig = record['signature']
    _check(sig['version'] == 1 and type(sig['bindings']) is int and sig['bindings'] > 0
           and type(sig['sheets']) is int and sig['sheets'] == 1, '验收版本、页数或关联数有误')
    _check(isinstance(sig['policy'], str) and len(sig['policy']) == 64
           and (release_policy is None or sig['policy'] == release_policy), '验收策略不匹配')
    d, m, archive = map(Path, sig['paths'])
    _check((d, m) == (drawing, model) and archive.is_absolute()
           and archive.suffix.lower() == '.zip', '验收路径与交付物不符')
    for name in ('original', 'relocated'):
        check = record[name]
        dd, mm = Path(check['drawing']), Path(check['model'])
        _check(dd.is_absolute() and mm.is_absolute() and dd.parent == mm.parent
               and (dd.name, mm.name) == (drawing.name, model.name)
               and ((dd.parent == drawing.parent) == (name == 'original')),
               '原目录或异目录验证路径不符')
        expected = dict(bindings=sig['bindings'], sheets=sig['sheets'], rebuilt=True, dangling=0)
        _check(_json({k: check[k] for k in expected}) == _json(expected), '双重建验收未通过')
    return archive


def job_policy(key,repair=None):
    """除正常逐字一致的工作副本外，只接受有等效证据的失效装饰螺纹修复。"""
    base=_key(['turret_job',key])
    if not repair:return base
    _check(repair.get('kind')=='CosmeticThread' and repair.get('repairs') and
           repair.get('before')==repair.get('after') and len(repair['before'])==64 and
           repair.get('mass') and all(len(row)>=10 for row in repair['mass']),
           '缺少当前零件的几何和质量等效记录')
    names=set()
    for r in repair['repairs']:
        _check(r.get('view') and r['source'] and r['source'] not in names and r.get('series'),
               '缺少唯一的装饰螺纹来源')
        names.add(r['source'])
        _check(len({tuple(z['xyz']) for z in r['series']})==len(r['series']) and
               all(z['feature'] and z['relations']>0 and z['dia']>z['pilot']>0
                   and len(z['xyz'])==3 for z in r['series']),'螺纹修复缺少真实孔和同心约束')
    return _key([base,repair])


class TurretCache:
    """一次任务一个对象。lookup() 在拉起 CAD 之前调用，publish() 在双验收之后调用。

    templates 和 policy 是本次生效的文件列表，settings 为配置、软件版本及工艺等
    JSON 参数。output 是可选的交付目录，release_policy 可绑定 Delivery.policy。
    路径参与键值，避免同名、异目录或重新命名的模型共用未经验证的外部引用。
    """

    def __init__(self, cache_dir, model, *, drawing=None, templates=(), policy=(),
                 settings=None, output=None, release_policy=None):
        self.cache_dir = _path(cache_dir)
        self.model = _regular(_path(model), '.sldprt')
        self.drawing = None if drawing is None else _regular(_path(drawing), '.slddrw')
        self.templates, self.policy = _paths(templates), _paths(policy)
        self.output = _path(output) if output is not None else None
        self.release_policy = release_policy
        self.settings = {} if settings is None else settings
        self._inputs = self._snapshot()
        self.key = _key(self._inputs)
        self.index = self.cache_dir / (self.key + '.json')

    def _snapshot(self):
        def item(path):
            return [str(path), _read(path)]

        return dict(version=1, cache_code=_read(_path(__file__)),
                    model=item(self.model), drawing=item(self.drawing) if self.drawing else None,
                    templates=[item(p) for p in self.templates], policy=[item(p) for p in self.policy],
                    output=str(self.output) if self.output else None,
                    settings=_key(self.settings), release_policy=self.release_policy)

    def _entry(self, drawing, model, record, result=None):
        drawing = _regular(_path(drawing), '.slddrw')
        model = _regular(_path(model), '.sldprt')
        record = _regular(_path(record), '.json')
        _check(drawing.parent == model.parent and record.parent != drawing.parent
               and self.cache_dir != drawing.parent and self.index != record
               and self.output in (None, drawing.parent), '交付目录、缓存或验收位置不符')
        record_hash, evidence = _read(record, json_file=True)
        archive = _verified(evidence, drawing, model, self.release_policy)
        hashes = dict(drawing=_read(drawing), model=_read(model), record=record_hash,
                      archive=_read(archive))
        repair = None
        _check(evidence['signature']['content'] ==
               {drawing.name: hashes['drawing'], model.name: hashes['model']}
               and hashes['archive'] == evidence['zip_sha256'], '验收之后交付物已改变')
        paths = dict(drawing=str(drawing), model=str(model), record=str(record), archive=str(archive))
        entry = dict(key=self.key, paths=paths, sha256=hashes)
        if result is not None:
            # 工艺是否待审来自本次作业回执，用户改动回执也必须重新确认。
            receipt = _regular(_path(result), '.json')
            checksum, details = _read(receipt, json_file=True)
            _check(details.get('success') is True and details.get('request_key') == self.key
                   and all(Path(details[k]) == Path(paths[k]) for k in ('model', 'drawing', 'record')),
                   '作业回执与本次交付物不符')
            entry['receipt'] = dict(path=str(receipt), sha256=checksum)
            repair = details.get('repair')
        if repair:
            _check(model.name == self.model.name and model != self.model and
                   repair['original'] == self._inputs['model'][1] and repair['copy'] == hashes['model']
                   and evidence['signature']['policy'] == job_policy(self.key, repair),
                   '修改副本缺少本件两次验收及装饰修复证据')
        else:
            _check(hashes['model'] == self._inputs['model'][1], '交付模型与本次输入内容不同')
        entry['proof'] = _proof(entry)
        return entry

    @staticmethod
    def _result(entry, cached):
        return dict(key=entry['key'], cached=cached, **{k: Path(v) for k, v in entry['paths'].items()})

    def lookup(self):
        """任何缺失、改动或验证失败均返回 None，绝不回写原件或修补记录。"""
        try:
            _, saved = _read(self.index, json_file=True)
            if saved['key'] != self.key or saved['proof'] != _proof(saved):
                return None
            paths = saved['paths']
            current = self._entry(paths['drawing'], paths['model'], paths['record'],
                                  saved.get('receipt', {}).get('path'))
            if current == saved and _key(self._snapshot()) == self.key:
                return self._result(current, True)
        except (CacheError, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            pass
        return None

    def publish(self, drawing, model, record, *, result=None):
        """同目录临时文件写完后无覆盖原子登记，已有不同结果时原样保留并报错。"""
        try:
            entry = self._entry(drawing, model, record, result)
            _check(_key(self._snapshot()) == self.key, '处理期间输入、模板或策略发生变化')
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            _check(self.cache_dir.resolve(strict=True) == self.cache_dir, '缓存目录不允许重定向')
            tmp = self.index.with_suffix('.' + uuid4().hex + '.tmp')
            try:
                with tmp.open('xb') as stream:
                    stream.write(_json(entry))
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    if os.name == 'nt':
                        # Windows rename 对已存在的目标失败。POSIX rename 会直接覆盖。
                        os.rename(tmp, self.index)
                    else:
                        os.link(tmp, self.index)
                except FileExistsError:
                    existing = self.lookup()
                    _check(existing == self._result(entry, True)
                           and _read(self.index, json_file=True)[1] == entry,
                           '已有登记发生变化，已保留原文件')
                    return existing
            finally:
                tmp.unlink(missing_ok=True)
            return self._result(entry, False)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
            raise CacheError(f'无法登记已验收交付物：{exc}') from exc
