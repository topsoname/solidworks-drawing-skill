"""A section depth belongs to the actual planar floor."""
import unittest
from types import SimpleNamespace as NS

from test_round_pockets import sample, actual
from section_spans import choices


def scene(scale=1.):
    s,ex=sample()
    actual(s,ex)
    s.face_at=lambda k:NS(GetClosestPointOn=lambda *p:p)
    m=[1,0,0, 0,0,-1, 0,1,0, .15,.18,.044,scale]
    def line(i,x,z,u,w):
        return [i,'l',150+scale*x,180+scale*z,150+scale*u,180+scale*w,
                44-44*scale,44-44*scale,[x,44,z],[u,44,w]]
    def pt(x,z):
        return [150+scale*x,180+scale*z,44-44*scale]
    g={1:line(1,1,31,6,31),2:line(2,6,70,6,31),4:line(4,22,73,9,73),
       3:[3,'c',150+9*scale,180+70*scale,6,90,44-44*scale,pt(6,70),pt(9,73),[9.,44.,70.]]}
    data=NS(views={'q':dict(type=2,scale=scale,mat=m)},G={'q':g},A={'q':{i:[-2,-2] for i in g}})
    return data,s,{f['j']:f for f in s.faces}


class FilletSection(unittest.TestCase):
    def test_depth_is_not_the_wall_length(self):
        for scale in (.5,1.,2.):
            d,s,ff=scene(scale)
            for ids in ([0,3],[3,0]):
                item,=choices(d,s,ff,ids,'step')
                self.assertEqual(item['axis'],'v')
                self.assertAlmostEqual(item['value'],42.)
                self.assertEqual(item['edges'],[1,4] if ids[0]==0 else [4,1])
                self.assertEqual(item['cut_faces'],list(ids))
                self.assertFalse(choices(d,s,ff,ids,'gap'))
                self.assertFalse(choices(d,s,ff,ids,'step','other'))

    def test_trimmed_section_only(self):
        for fault in ('floor','generator','arc','extra','depth','projection',
                      'offset','hole','access','stock','tangent','curve','owner'):
            d,s,ff=scene()
            g=d.G['q']
            if fault=='floor':g.pop(4)
            if fault=='generator':g.pop(2)
            if fault=='arc':g.pop(3)
            if fault=='extra':g[19]=[19]+g[3][1:]
            if fault=='depth':g[3][7][2]+=.01
            if fault=='projection':d.views['q']['type']=4
            if fault=='offset':g[4][8][1]+=.02
            if fault=='hole':ff[4]['code'][1]/=2
            if fault=='access':s.face_at=lambda k:NS(GetClosestPointOn=lambda *p:None)
            if fault=='stock':ff[0]['shop_stock']=True
            if fault=='tangent':g[3][5]=270
            if fault=='curve':g[3][9][0]-=.1
            if fault=='owner':d.A['q'][2]=[0,1]
            self.assertFalse(choices(d,s,ff,[0,3],'step'),fault)

    def test_only_a_step_request_requires_an_axial_cut(self):
        import round_sections
        from shop_rules import face_key
        d,s,ff=scene()
        s.config='exercise'
        from turret_physical_bores import build_holes
        pockets=build_holes(s)['round_pockets']
        face=lambda j:face_key(ff[j])
        a=dict(kind='span',mode='step',faces=[face(0),face(3)])
        case=dict(config=s.config,targets=dict(actions=[a]))
        q,=round_sections.requested(s,case,pockets)
        self.assertEqual(q['ids'],(1,))
        self.assertEqual(q['axis'],2)
        case['targets']['actions'].append(dict(kind='section_diameter',face=face(1)))
        self.assertEqual(round_sections.requested(s,case,pockets),[q])
        case['targets']['actions']=[dict(a,mode='outside',faces=[face(3),face(5)])]
        self.assertEqual(round_sections.requested(s,case,pockets),[])
