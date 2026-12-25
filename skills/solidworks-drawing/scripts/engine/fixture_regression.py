"""Use synthetic lengths and active local data, without bundling engineering files."""
from math import isclose
from datetime import date
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import fixture_sheet as fs
import fixture_native as ff
def suite():
    rims={0:(0.,0.,6),1:(500.,0.,12),2:(500.,683.,8),3:(0.,683.,3),4:(120.,0.,10),5:(860.,800.,7)}
    groups,links=fs.network(rims)
    assert len(groups)==2 and len(links)==5 and {p for p in links if p[0]==0}=={(0,0,4),(0,4,1),(0,3,2)}
    assert fs.order_centers([0,2,1,3,4],links)[:2]==[0,4]
    strokes=[[*rims[a][:2],*rims[b][:2]]for _,a,b in links]
    assert not fs.check_links(rims,strokes)['missing']
    assert len(fs.check_links(rims,strokes[:-1])['missing'])==1
    assert fs.essential_views({'A':['rim','side'],'B':['side'],'C':['slot']},['rim','side','slot'])==('A','C')
    available={4:[{'x':fs.Field((12,18,40,80),(120,30),True)}],3:[{'x':fs.Field((5,7,250,150),(120,30))}]}
    assert fs.fit(available)[0]==4 and fs.fit(available)[2]['x'][2]==90
    assert fs.fit(available,scale=(1,1))[0]==3 and fs.fit(available,paper=3,scale=.5)[1]==.5
    for kind in ('tap','blind','blind_cb'):
        assert '<HOLE-DEPTH>' in str(fs.hole_text(kind))
    for kind in ('mt','plain','diameter'):
        assert '通孔'in str(fs.hole_text(kind)) and '<HOLE-DEPTH>' not in str(fs.hole_text(kind))
    assert '通孔'in str(fs.hole_text('partial')) and 'threaddepth'in str(fs.hole_text('partial'))
    assert '反面'in str(fs.hole_text('cb',reverse=True))
    assert fs.table_operation('M8 <HOLE-DEPTH> 16')=='螺纹盲孔'
    assert fs.table_operation('M12 贯穿')=='螺纹通孔'
    assert fs.table_operation('<MOD-DIAM>17.5 贯穿 <HOLE-SPOT><MOD-DIAM>26 <HOLE-DEPTH>17.5',True).endswith('反面沉孔')
    def example(gap,axis=0):
        p=lambda x:[x,18][::1-2*axis]
        return [('v','a',axis,20,[p(0),p(gap)]),('v','b',axis,20,[p(2*gap),p(gap)])]
    assert not ff.common_tips(example(7))
    assert not ff.common_tips([example(3)[0]])
    for d in (0,1):
        assert [q['styles']for q in ff.common_tips(example(4.375,d))]==[[1,3],[1,3]]
        assert [q['styles']for q in ff.common_tips(example(7,d),obstructed=[('v','a',1)])]==[[1,3],[1,3]]
    assert not ff.common_tips([('v','e',0,4,[[0,0],[4,0]]),('w','f',0,4,[[4,0],[8,0]])])
    assert ff.design_identity({},drawing_no='00123')=={'名称':'','图号':'00123'}
    with TemporaryDirectory()as d:
        path=Path(d)/'property.drwprp'
        path.write_text('<Form><Control PropName="设计人员" DefaultValue="A"/><Control PropName="设计日期" Mode="Date"/><Control PropName="工艺日期" Mode="Date"/><Control PropName="图类"><Item>示例</Item></Control></Form>',encoding='utf8')
        kwargs=dict(product_code='00120',designation='00120定位工装',drawing_number='0008',revision=0,drawing_date=date(2026,1,1))
        f=SimpleNamespace(properties=path)
        val=ff.drawing_fields(f,{'设计人员':'B','设计日期':'2025/12/31'},**kwargs)
        assert val['名称']=='00120定位工装'and val['图号']=='0008'and val['版本']=='0'
        assert val['设计日期']=='2025/12/31'and val['工艺日期']=='2026/01/01' and val['设计人员']=='B'and val['图类']=='工装图'
        assert ff.drawing_fields(f,{},product_code='0009')['名称']=='0009'
        assert ff.drawing_fields(f,{},drawing_number='0009')['图号']=='0009'
        assert 'Sheet Scale' in val['比例']
    import fixture_form as form
    from frame_fit import slots
    assert [round(x,2)for x in slots(50,30,[1.6,3.2,6.3])]==[41.4,49.7,58.0]
    with TemporaryDirectory() as d:
        path=Path(d)/'page.drwprp'
        path.write_text('<Form><Control PropName="设计人员" DefaultValue="X"/><Control PropName="批准日期" Mode="Date"/></Form>',encoding='utf8')
        page=SimpleNamespace(properties=path)
        seed={'设计人员':'Y','名称':'$PRPSHEET:"名称"','版本':'$PRPSHEET:"版本"','图号':'$PRPSHEET:"图号"'}
        opts={'prefix':'00120','designation':'定位座','revision':0,'day':date(2026,1,6)}
        conf={'Description':'0001GZ0031'}
        a=form.resolve(page,seed,{},conf,**opts)
        assert [a[k] for k in ['设计人员','名称','图号','版本','批准日期']]==['Y','00120定位座','0001GZ0031','0','2026/01/06']
        assert form.resolve(page,a,{},conf,**opts)==a
        assert form.resolve(page,a)['名称']==a['名称']
        assert form.resolve(page,{},prefix='0004')['名称']=='0004'
        assert not form.resolve(page,{},configuration={'Description':'80x12'},designation='定位座')['图号']
        fields={k:[('$PRP:"'+k+'"','1:4' if k=='比例' else a[k])]for k in form.KEYS}
        assert form.compare(fields,a,(1,4))['名称']==a['名称']
        for action in [lambda:form.resolve(page,a,number='9999'),lambda:form.resolve(page,a,prefix='9321'),lambda:form.compare(fields,a,(1,2))]:
            try:action()
            except ValueError:pass
            else:raise AssertionError('未阻止属性冲突或显示错误')
    return True
if __name__=='__main__':
    assert suite()
    print('fixture checks passed')
