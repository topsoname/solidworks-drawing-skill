"""Artificial slot and half-shell geometry. No CAD files or cached answers."""
from copy import deepcopy
from itertools import permutations
from math import pi
import unittest

from test_slot_features import piece
from opening_sections import suggestions,half_options
import slot_features as sf


def shell(axes):
    # Axis is arbitrary, with unequal model offsets and reversed surface axes.
    a,b,c = axes
    d,ff,bores = piece(False,axes=axes)
    slot, = sf.find(ff,bores)
    o = slot['origins'][0]
    lo,hi = slot['interval']
    for j,x,y,r in [(31,lo,lo+2.,9.),(32,lo+2.,hi-2.,6.),(33,hi-2.,hi,9.)]:
        p = o.copy()
        p[c] = 45.
        n = [0.,0.,0.]
        n[c] = -1000. if j%2 else 1000.
        L, H = o.copy(), o.copy()
        L[c], H[c] = x,y
        L[a] -= r
        L[b] -= r
        H[b] += r
        ff[j] = dict(j=j,props=p+n+[r],code=[4002,pi*r*(y-x),L+H],rev=False)
    return d,ff,bores


def scan(ff,bores):
    return suggestions(ff,sf.find(ff,bores),{j:'a'+str(j) for j in ff})


def blocks():
    data,ff,bores = piece()
    for ix,dx in enumerate((54.,120.),start=1):
        def tag(k):return 100*ix+k
        for k in (1,2,4,5,7,8):
            f = deepcopy(ff[k])
            f['j'] = tag(k)
            for dim in (0,3):
                f['code'][2][dim] += dx
            if k in (5,7):
                f['props'][0] += dx
                bores[str(tag(k))] = [[tag(q) for q in e] for e in bores[str(k)]]
            ff[f['j']] = f
    return ff,bores


class OpeningSections(unittest.TestCase):
    def test_cut_recovers_hidden_land_all_axes(self):
        for axes in permutations(range(3)):
            data,ff,bores = shell(axes)
            item, = scan(ff,bores)['section_candidates']
            self.assertEqual(item['kind'],'half')
            self.assertEqual([r['radius'] for r in item['outside']],[9.,6.,9.])
            self.assertEqual(item['normal'],'XYZ'[axes[2]])
            self.assertEqual(item['divider_normal'],'XYZ'[axes[1]])
            options = half_options(item,{k:v['mat'] for k,v in data.views.items()})
            self.assertEqual(options,[dict(view='F',side=s) for s in ('bottom','top')])
            self.assertTrue(item['requires_trim_check'])

    def test_no_section_without_occlusion_and_symmetry(self):
        for change in ('outside','inside','gap','shift','broken','plane','opposite'):
            data,ff,bores = shell((0,1,2))
            if change=='outside':ff.pop(33)
            if change=='inside':ff[32]['rev']=True
            if change=='gap':
                ff[32]['code'][2][2]+=1.
                ff[32]['code'][2][5]-=1.
                ff[32]['code'][1]*=.5
            if change=='shift':ff[32]['props'][0]+=.4
            if change=='broken':ff[32]['code'][1]*=.85
            if change=='plane':ff[4]['code'][1]+=.5
            if change=='opposite':ff[32]['code'][2][0]+=6.;ff[32]['code'][2][3]+=6.
            self.assertFalse(scan(ff,bores)['section_candidates'],change)

    def test_spaced_pads_one_chain_no_permission_to_draw(self):
        ff,bores = blocks()
        slots = sf.find(ff,bores)
        keys = {k:str(k) for k in ff}
        hints = suggestions(ff,slots,keys)
        row, = hints['slot_rows']
        self.assertEqual(row['pitches'],[54.,66.])
        self.assertTrue(row['requires_same_operation'])
        self.assertNotIn('proposed_actions',row)
        self.assertFalse(hints['section_candidates'])
        row, = suggestions(ff,slots[::-1],keys,native=True)['slot_rows']
        self.assertEqual([r['value'] for r in row['proposed_actions']],[9.,36.,54.,66.])
        self.assertEqual(row['proposed_actions'][0]['same_operation'],row['ends'][1:])
        keys[2]=keys[5]
        duplicate, = suggestions(ff,slots,keys,native=True)['slot_rows']
        self.assertFalse(duplicate['proposed_actions'])
        ff[105]['shop_stock'] = ff[204]['shop_stock'] = True
        self.assertFalse(suggestions(ff,slots,keys,native=True)['slot_rows'])

    def test_stock_side_and_false_recess(self):
        ff,bores=blocks()
        slots=sf.find(ff,bores)
        for ix,t in enumerate(slots):
            t['planes'][0]=1
            t['entries'][0]=1
        keys = {k:str(k) for k in ff}
        t=deepcopy(slots[0])
        t.update(kind='round_end',axis=1,origins=[[92.,0.,56.]],ends=[1111],interval=[-14.,8.],
                 direction=[0.,0.,-1.],through=True,flanks=[4,8])
        keys[1111]='bowl'
        args=(ff,[*slots,t],keys)
        self.assertFalse(suggestions(*args,symmetry=[])['section_candidates'])
        ff[313]=dict(j=313,code=[4001,90.,[4.,-20.,18.,182.,12.,18.]],props=[0.,0.,-1.])
        keys[313]='base'
        full,=suggestions(*args,symmetry=[])['section_candidates']
        self.assertEqual((full['kind'],full['offset'],full['normal']),('full',-5.,'Y'))
        t['direction']=[0.,0.,1.]
        self.assertFalse(suggestions(*args,symmetry=[])['section_candidates'])
        slots[0]['interval']=[22.,32.]
        slots[1]['origins'][0][1]+=1.
        self.assertFalse(suggestions(*args,symmetry=[])['slot_rows'])
