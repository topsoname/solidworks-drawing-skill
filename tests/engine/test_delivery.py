"""离线交付回归。文件和读回结果都是测试样本，不会打开 SOLIDWORKS。"""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from drawing_delivery import Delivery,DeliveryError,identity,policy_fingerprint
from drawing_copies import digest


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.folder=self.base/'交付'
        self.folder.mkdir()
        self.d=self.folder/'零件.SLDDRW'
        self.m=self.folder/'零件.SLDPRT'
        self.d.write_bytes(b'drawing1')
        self.m.write_bytes(b'part')
        self.zip=self.base/'交付.zip'
        self.job=Delivery(self.d,self.m,self.zip,self.base/'记录',self.base/'试开',
                          policy=identity('original'),bindings=7)
        self.probes=[]

    def check(self,d,m,portable):
        self.probes.append(portable)
        self.assertEqual(self.folder!=d.parent,portable)
        self.assertEqual(d.parent,m.parent)
        self.assertEqual(d.read_bytes(),self.d.read_bytes())
        self.assertEqual(m.read_bytes(),self.m.read_bytes())
        return dict(model=str(m.resolve()),drawing=str(d.resolve()),bindings=7,
                    sheets=1,rebuilt=True,dangling=0)

    def test_first_complete_then_no_cad(self):
        a=self.job.run(self.check)
        self.assertFalse(a['cached'])
        self.assertEqual([False,True],self.probes)
        self.assertFalse(any(self.job.scratch.iterdir()))
        b=self.job.run(None)
        self.assertTrue(b['cached'])
        self.assertEqual(a['proof'],b['proof'])
        self.assertEqual([False,True],self.probes)
        with ZipFile(self.zip)as z:
            self.assertEqual(sorted(z.namelist()),sorted([self.d.name,self.m.name]))

    def test_same_name_same_size_new_content(self):
        first=self.job.run(self.check)
        for i,p in enumerate([self.d,self.m]):
            old=digest(self.zip)
            p.write_bytes(b'x'*p.stat().st_size)
            self.assertIsNone(self.job.reusable())
            result=self.job.run(self.check)
            self.assertFalse(result['cached'])
            self.assertNotEqual(result['proof'],first['proof'])
            self.assertEqual(digest(self.job.cache/'versions'/(old+'.zip')),old)
            self.assertEqual(self.probes,[False,True]*(i+2))

    def test_rule_or_template_change(self):
        rule=self.base/'rules'
        rule.write_text('v1')
        self.job.policy=policy_fingerprint([rule],{'version':1})
        self.job.run(self.check)
        rule.write_text('v2')
        self.job.policy=policy_fingerprint([rule],{'version':1})
        self.assertIsNone(self.job.reusable())
        self.assertFalse(self.job.run(self.check)['cached'])
        self.assertEqual(self.probes,[False,True]*2)

    def test_wrong_reference_never_committed(self):
        def wrong(d,m,portable):
            out=self.check(d,m,portable)
            if portable:out['model']=str(self.m.resolve())
            return out
        with self.assertRaises(DeliveryError):self.job.run(wrong)
        self.assertFalse(self.zip.exists())
        self.assertFalse(self.job.record.exists())
        self.assertFalse(any(self.job.scratch.iterdir()))

    def test_stale_or_untrusted_archive_preserved(self):
        self.job.run(self.check)
        with ZipFile(self.zip,'a')as f:f.writestr('../error.txt','bad')
        previous=self.zip.read_bytes()
        self.assertIsNone(self.job.reusable())
        with self.assertRaises(DeliveryError):self.job.run(self.check)
        self.assertEqual(self.zip.read_bytes(),previous)
        self.assertFalse((self.base/'error.txt').exists())

    def test_record_damaged_or_missing(self):
        self.job.run(self.check)
        self.job.record.write_text('{}')
        self.assertFalse(self.job.run(self.check)['cached'])
        self.job.record.unlink()
        self.assertFalse(self.job.run(self.check)['cached'])
        self.assertEqual(self.probes,[False,True]*3)

    def test_failed_rebuild_count_and_dangling(self):
        for field,value in [('bindings',6),('sheets',2),('dangling',1),('rebuilt',False)]:
            def fail(d,m,portable):
                info=self.check(d,m,portable)
                if portable:info[field]=value
                return info
            with self.subTest(field=field),self.assertRaises(DeliveryError):self.job.run(fail)
            self.assertFalse(self.job.record.exists())
            self.assertFalse(self.zip.exists())

    def test_no_success_if_source_changes_during_validation(self):
        def changed(d,m,portable):
            result=self.check(d,m,portable)
            if portable:self.d.write_bytes(b'drawing2')
            return result
        with self.assertRaises(DeliveryError):self.job.run(changed)
        self.assertFalse(self.zip.exists())
        self.assertFalse(self.job.record.exists())

    def test_archive_missing_regenerated_only_after_verified(self):
        self.job.run(self.check)
        self.zip.unlink()
        self.assertIsNone(self.job.reusable())
        self.assertFalse(self.job.run(self.check)['cached'])
        self.assertEqual(self.probes,[False,True]*2)


if __name__=='__main__':unittest.main()
