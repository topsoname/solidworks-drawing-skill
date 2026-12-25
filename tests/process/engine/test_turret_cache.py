"""端到端使用现行交付记录结构，模拟 CAD 的两次读回，不启动 SOLIDWORKS。"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drawing_delivery import Delivery, identity
from turret_cache import CacheError, TurretCache


class TurretCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.folder = self.base / '交付'
        self.folder.mkdir()
        self.model = self.base / '新件.SLDPRT'
        self.model.write_bytes(b'part1')
        self.old = self.base / 'baseline.SLDDRW'
        self.old.write_bytes(b'old1')
        self.template = self.base / '模板.drwdot'
        self.template.write_bytes(b'template1')
        self.policy = self.base / 'rules.py'
        self.policy.write_bytes(b'policy1')
        self.settings = dict(config='默认', host='29.5.1', views=['A', 'B'])
        self.d = self.folder / '新件_加工.SLDDRW'
        self.m = self.folder / self.model.name
        self.d.write_bytes(b'drawing1')
        self.m.write_bytes(self.model.read_bytes())
        self.job = Delivery(self.d, self.m, self.base / '交付.zip', self.base / '验收',
                            self.base / '试开', policy=identity('policy1'), bindings=8)
        self.job.run(lambda d, m, portable: dict(
            model=str(m.resolve()), drawing=str(d.resolve()), bindings=8,
            sheets=1, rebuilt=True, dangling=0))
        self.record = self.job.record
        self.args = (self.d, self.m, self.record)
        self.cache = self.new()

    def new(self, **options):
        args = dict(model=self.model, templates=[self.template], policy=[self.policy],
                    output=self.folder, settings=self.settings, release_policy=self.job.policy)
        args.update(options)
        return TurretCache(self.base / '缓存', **args)

    def test_first_publish_then_no_cad(self):
        self.assertIsNone(self.cache.lookup())
        self.assertFalse(self.cache.index.parent.exists())
        first = self.cache.publish(*self.args)
        self.assertFalse(first['cached'])
        self.assertEqual(first['archive'], self.job.archive)
        self.assertEqual(self.new().lookup(), dict(first, cached=True))
        self.assertEqual(self.cache.publish(*self.args), dict(first, cached=True))
        self.assertEqual(set(self.folder.iterdir()), {self.d, self.m})
        self.assertEqual(list(self.cache.index.parent.iterdir()), [self.cache.index])

    def test_paths_and_parameters_are_separate(self):
        self.cache.publish(*self.args)
        other = self.base / '另一路径' / self.model.name
        other.parent.mkdir()
        other.write_bytes(self.model.read_bytes())
        for options in (dict(model=other), dict(drawing=self.old),
                        dict(output=self.base / '另一交付目录'), dict(policy=[]),
                        dict(settings=dict(self.settings, config='单独配置')),
                        dict(release_policy=identity('changed'))):
            with self.subTest(options=options):
                other_cache = self.new(**options)
                self.assertNotEqual(other_cache.key, self.cache.key)
                self.assertIsNone(other_cache.lookup())
        self.assertEqual(self.new(settings=dict(reversed(list(self.settings.items())))).key,
                         self.cache.key)
        other.write_bytes(b'part2')
        with self.assertRaises(CacheError):
            self.new(model=other).publish(*self.args)
        with self.assertRaises(CacheError):
            self.new(release_policy=identity('changed')).publish(*self.args)

    def test_input_changes_same_size_and_timestamp(self):
        cache = self.new(drawing=self.old)
        cache.publish(*self.args)
        for p in (self.old, self.model, self.policy, self.template):
            with self.subTest(path=p):
                old, timestamp = p.read_bytes(), p.stat()
                p.write_bytes(old[:-1] + b'2')
                os.utime(p, ns=(timestamp.st_atime_ns, timestamp.st_mtime_ns))
                self.assertIsNone(cache.lookup())
                self.assertNotEqual(self.new(drawing=self.old).key, cache.key)
                with self.assertRaises(CacheError):
                    cache.publish(*self.args)
                p.write_bytes(old)
                self.assertTrue(cache.lookup()['cached'])
        self.settings['views'].append('C')
        self.assertIsNone(cache.lookup())
        with self.assertRaises(CacheError):
            cache.publish(*self.args)

    def test_output_record_or_archive_change_never_overwrites(self):
        self.cache.publish(*self.args)
        saved = self.cache.index.read_bytes()
        for p in (*self.args, self.job.archive):
            with self.subTest(path=p):
                old = p.read_bytes()
                # 验收 JSON 尾部空白不影响 proof，原始记录的 SHA 仍须识别变更。
                changed = old + b' ' if p == self.record else old[:-1] + bytes([old[-1] ^ 1])
                p.write_bytes(changed)
                self.assertIsNone(self.cache.lookup())
                with self.assertRaises(CacheError):
                    self.cache.publish(*self.args)
                self.assertEqual(self.cache.index.read_bytes(), saved)
                self.assertEqual(p.read_bytes(), changed)
                p.unlink()
                self.assertIsNone(self.cache.lookup())
                p.write_bytes(old)
                self.assertTrue(self.cache.lookup()['cached'])

    def test_malformed_or_single_validation_cannot_be_registered(self):
        original = json.loads(self.record.read_text('utf8'))
        for field, change in [('original', dict(rebuilt=False)), ('relocated', dict(dangling=1)),
                              ('relocated', dict(model=str(self.m), drawing=str(self.d))),
                              ('relocated', dict(bindings=7))]:
            with self.subTest(field=field, change=change):
                bad = dict(original, **{field: dict(original[field], **change)})
                bad.pop('proof')
                bad['proof'] = identity(bad)
                self.record.write_text(json.dumps(bad), encoding='utf8')
                with self.assertRaises(CacheError):
                    self.cache.publish(*self.args)
                self.assertFalse(self.cache.index.exists())
        self.record.write_bytes(b'{}')
        with self.assertRaises(CacheError):
            self.cache.publish(*self.args)

    def test_existing_unknown_index_is_never_replaced(self):
        self.cache.index.parent.mkdir()
        self.cache.index.write_bytes(b'user changes')
        self.assertIsNone(self.cache.lookup())
        with self.assertRaises(CacheError):
            self.cache.publish(*self.args)
        self.assertEqual(self.cache.index.read_bytes(), b'user changes')
        self.assertEqual(list(self.cache.index.parent.iterdir()), [self.cache.index])

    def test_interrupted_write_has_no_visible_index(self):
        with patch('turret_cache.os.fsync', side_effect=OSError('disk full')):
            with self.assertRaises(CacheError):
                self.cache.publish(*self.args)
        self.assertEqual(list(self.cache.index.parent.iterdir()), [])
        self.assertIsNone(self.cache.lookup())
        self.assertFalse(self.cache.publish(*self.args)['cached'])

    def test_concurrent_publish_never_replaces(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.new().publish(*self.args), range(8)))
        self.assertEqual(sum(not r['cached'] for r in results), 1)
        self.assertTrue(self.cache.lookup()['cached'])
        self.assertEqual(list(self.cache.index.parent.iterdir()), [self.cache.index])


if __name__ == '__main__':
    unittest.main()
