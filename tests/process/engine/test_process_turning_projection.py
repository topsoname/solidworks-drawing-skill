"""Current model and drawing view safeguards, without a CAD dependency."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch

from process_turning_projection import _follow, native_profile
from rough_profile_cases import blind


def part(path):
    return NS(GetType=1,GetPathName=str(path),IsOpenedReadOnly=True,
              GetBodies2=lambda *_:['only solid'],
              ConfigurationManager=NS(ActiveConfiguration=NS(Name='work')))


class ModelScan(TestCase):
    def test_current_blank_guides_projection_before_a_view_exists(self):
        basis=blind()
        scan=NS(faces=basis['faces'],config='work')
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'work.sldprt'
            p.write_bytes(b'blank')
            model=part(p)
            with patch('turret_scan.scan_model',return_value=scan),patch(
                    'process_section_trace.rings',return_value=dict(section_rings=basis['section_rings'])) as find:
                q=native_profile(model,api=dict(call=id,vector=list))
            self.assertEqual(q['model_digest'],sha256(b'blank').hexdigest())
            self.assertEqual(q['faces'],basis['faces'])
            self.assertEqual(q['config'],'work')
            self.assertEqual(q['solid_count'],1)
            self.assertTrue(find.call_args.kwargs['rough_turning'])

    def test_mixed_configs_and_changed_sources_do_not_produce_plans(self):
        basis=blind()
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'new.sldprt'
            for mode in ('changed','location','unreadable','multi','instance','missing','partial'):
                with self.subTest(mode=mode):
                    p.write_bytes(b'initial')
                    model=part(p)
                    scan=NS(faces=basis['faces'],config='work')
                    if mode=='instance':scan.config='other'
                    if mode=='multi':model.GetBodies2=lambda *_:[1,2]
                    if mode=='unreadable':model.IsOpenedReadOnly=False
                    def read(*args,**kw):
                        if mode=='changed':p.write_bytes(b'changed')
                        if mode=='location':model.GetPathName=str(p.with_name('other.sldprt'))
                        if mode=='missing':return {}
                        if mode=='partial':scan.faces=scan.faces[1:]
                        return dict(section_rings=basis['section_rings'])
                    with patch('turret_scan.scan_model',return_value=scan),patch(
                            'process_section_trace.rings',side_effect=read),self.assertRaises(ValueError):
                        native_profile(model,api=dict(call=id,vector=list))

    def test_horizontal_follow_returns_the_parent_even_on_failure(self):
        class Parent:
            def __init__(self,linked):
                self.linked=linked
                self.child=NS(Position=[.21,.12])
                self.pos=[.08,.12]

            @property
            def Position(self):
                return self.pos

            @Position.setter
            def Position(self,p):
                self.pos=p
                if self.linked:self.child.Position[1]=p[1]
        for linked in (True,False):
            v=Parent(linked)
            if linked:_follow(v,v.child,list)
            else:
                with self.assertRaises(ValueError):_follow(v,v.child,list)
            self.assertEqual(v.pos,[.08,.12])
            self.assertEqual(v.child.Position,[.21,.12])
