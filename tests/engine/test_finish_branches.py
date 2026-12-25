from unittest import TestCase
from test_turret_surfaces import variant
from turret_surfaces import analyze_surfaces
from finish_branches import propose


def sample(tips=(110,110)):
    geo,adj,faces,views,rows,refs=variant(70,1.,[255]*3,(200,100))
    rows['left'].clear()
    process=dict(symbol=1,lay=0,around=False,texture=-1,grinding=False,gost=False,
                 fields=['','','','','0.8','','','','',''])
    a=dict(n='Ra',t=7,kind=1,targets=[46,511],p=[239,130,0],
           leader=[[239,130,0,242,130,0,x,y,30] for x,y in zip((200,270),tips)],
           text=[['0.8',240,135,0,3.5,0]],process=process)
    rows['section'].append(a)
    wanted={823:'0.8',117:'0.8'}
    def run():
        def analyze(items):
            return analyze_surfaces(geo,adj,faces,views,items,refs,requirements=wanted)
        out=analyze(rows)
        propose(out,rows,wanted,analyze)
        return out
    return a,run,wanted


class Branches(TestCase):
    def test_cover_all_faces_and_preserve_order_of_roundtrip_pairs(self):
        a,run,_=sample()
        for _ in range(2):
            out=run()
            self.assertEqual(out['coverage']['verified'],[117,823])
            self.assertEqual(out['stats']['identified'],1)
            self.assertEqual(out['symbols'][0]['edges'],a['targets'])
            self.assertEqual(out['additions']+out['finishes']+out['review'],[])
            a['leader'].reverse()
            a['targets'].reverse()

    def test_corner_rebound_keeps_original_and_proposes_direct_alternatives(self):
        a,run,req=sample((115,110))
        out=run()
        self.assertEqual(out['review'][0]['corners'],[46])
        self.assertEqual(out['coverage']['verified'],[])
        self.assertEqual(out['additions'],[])
        self.assertEqual(out['branch_repair']['faces'],[117,823])
        self.assertEqual(len(out['branch_repair']['sites']),2)
        req[823]='1.6'
        self.assertNotIn('branch_repair',run())

    def test_no_automatic_replacement_if_one_tip_moved_or_lost(self):
        for state in ('lost','swapped','short','wrong','additional','dangling'):
            a,run,_=sample()
            if state=='lost':a['leader'].pop()
            if state=='swapped':a['targets'].reverse()
            if state=='wrong':a['leader'][0][-3]+=.1
            if state=='short':a['leader'][1]=[]
            if state=='additional':a['process']['fields'][0]='磨削'
            if state=='dangling':a['ref']=True
            out=run()
            self.assertEqual(out['coverage']['verified'],[])
            self.assertTrue(out['review'])
            self.assertNotIn('branch_repair',out)
            self.assertEqual(out['additions'],[])
