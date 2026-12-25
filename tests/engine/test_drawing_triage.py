import json
import unittest
from drawing_triage import build

def inventory():
    h=dict(face=7,kind='thread',entry=[22.,30.,6.],spec='M8',normal=[0.,0.,1.],
           diameter=6.8,bore_through=True,tap_through=False,nominal_thread_depth=12.,
           physical_faces=[7,8],stages=[dict(kind='thread',depth=12.)])
    return dict(holes=[h],solid_profiles=[]),dict(holes=[])

class ReviewQueue(unittest.TestCase):
    def test_clear_part_needs_no_questions(self):
        inv=inventory()
        q=build(inv,dict(issues=[]))
        self.assertEqual((q['count'],q['context'],q['guidance']),(0,{},{}))
        inv[0]['solid_profiles'].extend([dict(kind='through',faces=[9]),dict(kind='uncertain',faces=[10])])
        task,=build(inv,dict(issues=[]))['tasks']
        self.assertEqual(task['faces'],[10])

    def test_failed_native_hook_is_the_cause_not_two_questions(self):
        r=dict(issues=[['F','hole',3,'error'],['实体差集','absent',[7]],['F','hole',3,'error']],
               failed_groups={'F':{'3':[7]}},openings={'F':[dict(id=7,edge=3,point=[12.,15.])]})
        q=build(inventory(),r,model='a',config='work')
        self.assertEqual(q['count'],1)
        t=q['tasks'][0]
        self.assertEqual((t['view'],t['faces'],t['edges'],t['missing']),('F',[7],3,[7]))
        self.assertEqual(q['context']['7']['openings'][0]['point'],[12.,15.])
        self.assertTrue(q['context']['7']['bore_through'])
        self.assertFalse(q['context']['7']['tap_through'])
        self.assertEqual(build(inventory(),json.loads(json.dumps(r)),model='a',config='work'),q)
        self.assertNotEqual(build(inventory(),r,model='b',config='work')['tasks'][0]['id'],t['id'])

    def test_source_diff_attaches_the_actual_wizard(self):
        inv=inventory()
        inv[1]['holes']=[dict(codes=[15],spec='M10x1',thread=9.,center=[0,0,3])]
        r=dict(issues=[['孔口数量与同轴分层统计不一致',2,1],
                       ['向导圆柱未归属',[15]],['三维向导入口无实体归属','h15']])
        q=build(inv,r)
        self.assertEqual(q['by_route'],{'body':1})
        self.assertIn('conflict',q['context']['15']['wizard'][0])

    def test_readability_and_datum_evidence(self):
        r=dict(issues=[['孔位难追',[dict(view='R',hole='RD4',dimensions=['RD7'])]],
                       ['装配',dict(faces=[8],reason='支承面不共面')]],
               groups=[(('right','RD4'),[7],'hole')],routing=[(('right','RD4'),'R',[23,15])],
               fixture=dict(complete=False,faces={'A':[8]}))
        q=build(inventory(),r)
        self.assertEqual(q['by_route'],{'datum':1,'layout':1})
        self.assertEqual(q['tasks'][1]['faces'],[7])
        self.assertEqual(q['fixture']['faces'],{'A':[8]})
        self.assertEqual(q['context']['8']['face'],7)
        self.assertEqual(build(inventory(),json.loads(json.dumps(r)))['tasks'],q['tasks'])

    def test_keeps_axis_choices_and_independent_gaps(self):
        q=build(inventory(),dict(issues=[
              ['无法判定保留状态',dict(member='h7',reason='ambiguous_pair_axis',axes=[[0,1,0],[0,2,0]])],
              ['实体差集','absent',[7,13]],['实体差集','duplicates',[15]]]))
        self.assertEqual(q['by_route'],dict(body=2,pattern=1,attachment=1))
        self.assertEqual(len(next(r for r in q['tasks'] if r['route']=='pattern')['evidence']['axes']),2)
