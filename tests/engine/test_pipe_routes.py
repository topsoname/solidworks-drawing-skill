from itertools import product
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from pipe_routes import evaluate
from draw_projectors import solve
from dimension_evidence import check
from drawing_triage import build


def case():
    # A generated path and its registered drawings, not an exam key.
    p=[(12,5,8),(12,10,8),(0,10,8),(0,10,0),(0,0,0),
       (0,0,4),(12,0,4),(12,0,8),(24,0,8),(24,0,0),(24,5,0)]
    return dict(id='bend',kind='pipe_route',given=picture(p))


def picture(points):
    def project(p,v):
        x,y,z=p
        return {'F':(x,z),'U':(x,y),'L':(-y,z)}[v]
    return {v:sorted({tuple(sorted((project(a,v),project(b,v))))
                       for a,b in zip(points,points[1:]) if project(a,v)!=project(b,v)})
            for v in 'FUL'}


class Routes(TestCase):
    def test_paths_are_separate_and_reprojected(self):
        q=case()
        row,svg=solve(q)
        panels=ET.fromstring(svg).findall('{*}g')
        self.assertEqual(len(panels),2)
        self.assertEqual(len({p.find('{*}g').attrib['transform'] for p in panels}),1)
        self.assertEqual(svg.count('id="route-'),2)
        self.assertTrue(row['complete'])
        self.assertEqual(row['issues'],['different_routes'])
        self.assertEqual(len(row['candidates']),2)
        self.assertEqual(len({r['centerline_mm'] for r in row['candidates']}),1)
        ev=check(q)
        tri=build(({},{}),dict(evidence=[ev],issues=[('evidence','bend',ev['issues'])]))
        self.assertEqual(tri['count'],1)
        focus=row['inspect']
        for key,choice in [('via','present'),('avoid','absent')]:
            picked=evaluate(dict(q,**{key:[focus['midpoint']]}))
            self.assertEqual(picked['stations'],row['stations'])
            self.assertFalse(picked['issues'])
            path=picked['candidates'][0]['path']
            self.assertEqual(path,row['candidates'][focus[choice][0]-1]['path'])

    def test_closed_and_open_ambiguity(self):
        p=[(0,0,0),(3,0,0),(3,8,0),(0,8,0),(0,0,0)]
        q=dict(kind='pipe_route',closed=True,given=picture(p))
        row,svg=solve(q)
        self.assertEqual(row['candidates'][0]['centerline_mm'],22.)
        self.assertFalse(row['issues'])
        self.assertNotIn('<circle ',svg)
        self.assertIn('no_simple_path_on_grid',evaluate(dict(q,closed=False))['issues'])

    def test_evidence_and_caps(self):
        q=case()
        t=evaluate(dict(q,via=[[1,1,1]]))
        self.assertEqual(t['issues'],['unreachable_point'])
        q['ends']=[(24,5,0),(12,5,8)]
        for p in evaluate(q)['candidates']:
            self.assertEqual(p['path'][0],q['ends'][0])
        with patch('pipe_routes._CAP',1):
            result,ink=solve(q)
            self.assertIn('search_limit',result['issues'])
            self.assertIsNone(ink)
            self.assertFalse(result['complete'])
        with self.assertRaises(ValueError):evaluate(dict(q,closed=True))
        with self.assertRaises(ValueError):evaluate(dict(q,eye=[0,1,1]))
        with self.assertRaises(ValueError):evaluate(dict(q,avoid=[q['ends'][0]]))
        with self.assertRaises(ValueError):evaluate(dict(q,stations={'X':[1.e-7]}))
        with self.assertRaises(ValueError):evaluate(dict(q,given={'F':[[[1,2],[3,4]]],'U':[]}))

    def test_missing_interval(self):
        q=case()
        q['given']['F'].append([(24,8),(26,8)])
        res=evaluate(q)
        self.assertIn('unmatched_projection',res['issues'])
        self.assertEqual(res['unsupported'][0]['view'],'F')

    def test_all_unbranched_open_paths_on_unit_cube(self):
        # Independently enumerate walks on the cube, comparing by ink
        # and unoriented segment set. A coincident return is legal.
        nodes=list(product((0,1),repeat=3))
        by_ink={}
        def walk(path):
            if len(path)>=3 and path[0]<path[-1]:
                pic=picture(path)
                key=tuple(tuple(r) for r in pic.values())
                edges=frozenset(tuple(sorted(t)) for t in zip(path,path[1:]))
                by_ink.setdefault(key,set()).add(edges)
            for v in nodes:
                if v not in path and sum(a!=b for a,b in zip(path[-1],v))==1:walk(path+[v])
        for v in nodes:walk([v])
        for key,expected in by_ink.items():
            given={v:list(r) for v,r in zip('FUL',key)}
            rows=evaluate(dict(kind='pipe_route',given=given))
            self.assertTrue(rows['complete'])
            result=set()
            for opt in rows['candidates']:
                p=opt['path']
                result.add(frozenset(tuple(sorted(t)) for t in zip(p,p[1:])))
            self.assertEqual(result,expected)
