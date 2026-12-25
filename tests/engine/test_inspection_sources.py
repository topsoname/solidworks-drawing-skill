from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest
from unittest.mock import patch
import inspection_sources as src

class SourceIndex(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home=Path(d.name).resolve(strict=True)  # Expand Windows 8.3 temp directories just as the CAD reader does.
        start=patch.multiple(src,ROOT=self.home,BASE=self.home,CONFIG=self.home/'settings.json',
                             HOST=self.home/'SLDWORKS.exe',INTEROP=self.home/'interop.dll')
        start.start();self.addCleanup(start.stop)
        self.A=self.home/'New.SLDASM'
        self.p=self.home/'Stage.SLDPRT'
        self.b=self.home/'Bearing.SLDPRT'
        for f in [self.A,self.p,self.b]:f.write_text('local geometry')
        self.req=dict(part=str(self.p),document=str(self.A),instance='Stage-1')
        self.sw=SimpleNamespace(GetDocumentDependencies2=lambda f,*args:
                ['stage',str(self.p),'b',str(self.b)] if Path(f)==self.A else [])
        self.r=self.home/'reports'/'assembly-demo.json'
        self.r.parent.mkdir()

    def capture(self):
        meta=src.capture(self.sw,'assembly',self.req)
        self.assertTrue(meta)
        report=dict(action='assembly',assembly_digest=src.digest(self.A),model_digest=src.digest(self.p),
                sources=meta,evidence=dict(instance='Stage-1'))
        self.r.write_text(json.dumps(report),encoding='utf8')
        src.register(self.r,report)
        return meta

    def test_all_components_and_instance_are_part_of_the_input(self):
        meta=self.capture()
        self.assertTrue(src.unchanged(meta,[str(self.p),str(self.b)]))
        self.assertFalse(src.unchanged(meta,[str(self.p),str(self.home/'Unknown.SLDPRT')]))
        self.assertIsNone(src.lookup('assembly',dict(self.req,instance='Stage-2')))
        self.assertEqual(src.lookup('assembly',self.req)[0],self.r)
        self.b.write_text('local geometry changed')
        self.assertIsNone(src.lookup('assembly',self.req))

    def test_changed_source_or_damaged_report_do_not_pass(self):
        self.capture()
        (self.home/'engine.py').write_text('x=1')
        self.assertIsNone(src.lookup('assembly',self.req))
        self.capture()
        self.r.write_text('{}')
        self.assertIsNone(src.lookup('assembly',self.req))

    def test_disabled_for_untracked_or_unresolved_inputs(self):
        for refs in [[],['component'],['x','relative.sldprt'],['p',str(self.p),'other',str(self.home/'body.stp')]]:
            fake=SimpleNamespace(GetDocumentDependencies2=lambda *args:refs)
            self.assertIsNone(src.capture(fake,'assembly',self.req))

    def test_one_session_and_no_start_on_a_read_hit(self):
        import desktop_tasks as tasks
        calls=[]
        @contextmanager
        def own():
            calls.append('start')
            try:yield 'lease'
            finally:calls.append('close')
        self.capture()
        with patch.object(tasks,'owned_session',own):
            with tasks.lazy_session() as acquire:
                self.assertEqual(tasks.run_task('assembly',owner=acquire,**self.req)[0],self.r)
            self.assertEqual(calls,[])
            with tasks.lazy_session() as acquire:
                self.assertEqual('lease',acquire())
                self.assertEqual('lease',acquire())
            self.assertEqual(calls,['start','close'])
