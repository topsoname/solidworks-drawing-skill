"""Ordered assembly targets, independent positions and a single load of each part."""
import json
from copy import copy
from unittest import TestCase
from unittest.mock import patch

import assembly_review as assembly
import desktop_tasks as tasks
import inspection_sources as src
from test_review_adapters import assembly_case
import test_inspection_sources as fixtures


class Occurrences(TestCase):
    def test_instances_share_only_model_geometry(self):
        doc,members,case=assembly_case()
        shaft,base=members
        shaft.GetMates=[]
        second=copy(shaft)
        second.Name2='第二个'
        second.Transform2=copy(second.Transform2)
        second.Transform2.ArrayData=list(second.Transform2.ArrayData)
        second.Transform2.ArrayData[9]+=.003
        members.append(second)
        specs=[dict(part=case),dict(part=shaft.GetPathName,instance=shaft.Name2),
               dict(part=second.GetPathName,instance=second.Name2)]
        with patch.object(assembly.turret_scan,'scan_model',wraps=assembly.turret_scan.scan_model) as read:
            with patch.object(assembly,'_surfaces',side_effect=AssertionError):
                snapshots=assembly.capture_assemblies(doc,specs)
            self.assertEqual(read.call_count,2)
        for spec,value in zip(specs,snapshots):
            individual=assembly.capture_assembly(doc,spec['part'],instance=spec.get('instance'))
            self.assertEqual(value,individual)
        self.assertNotEqual(snapshots[1]['interfaces']['leaves'][0]['xf'],
                            snapshots[2]['interfaces']['leaves'][0]['xf'])
        self.assertNotEqual(snapshots[1]['mates']['where'],snapshots[2]['mates']['where'])
        with self.assertRaises(ValueError):
            assembly.capture_assemblies(doc,[specs[0],dict(part=shaft.GetPathName)])
        with self.assertRaises(ValueError):
            assembly.capture_assemblies(doc,specs[:1]*2)

    def test_inconsistent_configuration(self):
        doc,members,case=assembly_case()
        members[0].ReferencedConfiguration='不同配置'
        with self.assertRaises(ValueError):
            assembly.capture_assemblies(doc,[dict(part=case),dict(part=members[0].GetPathName)])


class Batch(TestCase):
    setUp=fixtures.SourceIndex.setUp

    def test_one_load_separate_evidence_and_subsequent_hits(self):
        models=[self.p,self.b,self.b]
        names=['Stage-1','Bearing-1','Bearing-2']
        calls=[]
        def submit(action,owner,fresh,additional,**request):
            calls.append((request['instance'],len(additional)))
            parent=src.capture(self.sw,action,dict(request,additional=additional))
            for i,selected in enumerate([request]+additional):
                path=self.r if not i else self.r.with_name(self.r.stem+'-'+str(i)+'.json')
                target=dict(selected,document=self.A)
                meta=src.per_target(parent,target)
                report=dict(action=action,evidence=dict(instance=selected['instance']),sources=meta,
                            model_digest=src.digest(target['part']),assembly_digest=src.digest(self.A),
                            assembly_path=str(self.A))
                path.write_text(json.dumps(report),encoding='utf8')
                if i==0:
                    src.register(path,report)
                    first=path,report
            return first
        with patch.object(tasks,'run_task',submit):
            first=tasks.assembly_reports(models,self.A,instances=names,owner='test')
            self.assertEqual([r['evidence']['instance'] for _,r in first],names)
            self.assertEqual(calls,[('Stage-1',2)])
            with patch.object(src,'_references',wraps=src._references) as verify:
                self.assertEqual(tasks.assembly_reports(models,self.A,instances=names),first)
                self.assertEqual(verify.call_count,1)
            self.assertEqual(calls,[('Stage-1',2)])
            self.b.write_text('new geometry')
            tasks.assembly_reports(models,self.A,instances=names)
            self.assertEqual(calls,[('Stage-1',2)]*2)
            tasks.assembly_reports(models,self.A,instances=names,fresh=True)
            self.assertEqual(len(calls),3)
