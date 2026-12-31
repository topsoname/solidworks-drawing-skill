"""Use synthetic lengths and active local data, without bundling engineering files."""
from math import isclose
from datetime import date
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import fixture_sheet as fs
import fixture_native as ff
def suite():
    from factory_job import front_basis
    view=dict(source='example',front='F')
    installed=dict(source='assembly',front='U')
    for family,expected in [('plate',view),('stand',view),('block',view)]:
        assert front_basis(dict(family=family,reference=view,installation=installed))==expected
    assert front_basis(dict(family='block',reference=view))==view
    assert front_basis(dict(family='block',front_policy='installation',reference=view,installation=installed))==installed
    try:front_basis(dict(family='block',front_policy='installation',reference=view,installation={'front':'U'}))
    except ValueError:pass
    else:raise AssertionError('未核实安装朝向来源')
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
    assert fs.table_operation('<MOD-DIAM>17.5 贯穿 <HOLE-SPOT><MOD-DIAM>26 <HOLE-DEPTH>17.5',True).endswith('背面沉孔')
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
        assert val['名称']=='00120定位工装'and val['图号']=='0008'and val['版本']=='00'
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
        assert [a[k] for k in ['设计人员','名称','图号','版本','批准日期']]==['Y','00120定位座','0001GZ0031','00','2026/01/06']
        assert form.resolve(page,{},model={'版本':'4'},number='079')['版本']=='00'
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
    from factory_job import production_views
    from factory_layout import common_lanes,small_iso
    from factory_holes import content,point_exits
    from factory_datum import walk,stations
    from factory_emit import clearance,reroute
    from factory_spacing import compact_digits
    def reject(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('未阻止错误绑定或标注')
    assert front_basis(dict(family='block',front_policy='reference',reference=view,installation=installed))==view
    cov={'front':['rim'],'top':['foot'],'bottom':['foot'],'iso2':['rim'],'section':['foot','blind']}
    assert production_views(cov,['rim','foot'],['front','top'],'front',sections=['section'])==['front','top','I']
    assert production_views(cov,['rim','foot','blind'],['front','top'],'front',sections=['section'],interior=['blind'])==['front','section','I']
    reject(lambda:production_views(cov,['rim','blind'],[],'front',sections=['section']))
    lanes=[dict(id=k,axis='v',side=-1,ends=ab,outside=out)for k,ab,out in [('total',[65,15],False),('upper',[56,63],True),('lower',[15,49],False)]]
    a=common_lanes([52,15,99,65],lanes)
    assert a==common_lanes([52,15,99,65],lanes[::-1])and isclose(a['upper'],46.8) and a['upper']==a['lower'] and isclose(a['total'],41.7)
    ax,ay,den=small_iso(84,128,(2,2),(5,5,47,50),1)
    assert den>=4 and ax-42/den>5 and ay+64/den<50
    mat=[1,0,0,0,1,0,0,0,1,0,0,0,1]
    gs={'0':[0,'l',0,0,90,0],'1':[1,'l',0,30,90,30],'2':[2,'l',0,30,0,190],
        '3':[3,'c',50,130,12,360],'4':[4,'c',70,130,12,360]}
    sc={'G':{'V':gs},'ex':{'V':{'mat':mat}}}
    host=[0,30,0,90,190,0]
    assert stations(sc,'V',[4,3],0,2,host)==[2,3,4]
    assert stations(sc,'V',[4,3],1,1,host)==[1,4]
    assert stations(sc,'V',[3],1,0,host)==[0,3]
    reject(lambda:stations(sc,'V',[3],1,0,[0,131,0,90,190,0]))
    job={'view':'V','origin':[2,0],'face':host,'ids':[3]}
    tag=lambda n,k,r,mm:dict(k='V',kind=k,ref=r,n=n,mm=mm)
    dx=tag('a','h',[2,3],50)
    reject(lambda:walk(sc,[dx,tag('b','v',[1,3],100)],job))
    assert walk(sc,[dx,tag('b','v',[0,3],130)],job)[1]['stations']==[130]
    from factory_datum import shared_origins,transfer
    sc['G']['R']={'0':[0,'l',160,26,205,26],'2':[2,'l',205,26,205,88],'5':[5,'l',160,26,160,88]}
    sc['ex']['R']={'mat':[-1,0,0,0,1,0,0,0,-1,.205,.026,0,.5]}
    assert transfer(sc,('V',0,2),'R',0)==2
    assert len(shared_origins(sc,[job,{'view':'R','origin':[2,0]}]))==2
    reject(lambda:shared_origins(sc,[job,{'view':'R','origin':[5,0]}]))
    from factory_spacing import arrow_fit
    assert arrow_fit(13,'20')['room']>0 and arrow_fit(13,'20')['arrow']==1
    assert arrow_fit(23,'20')['arrow']==0
    sides={('v','a'):0,('v','b'):1}
    for d in (0,1):
        assert len(ff.common_tips(example(13,d),sides=sides))==2
        assert not ff.common_tips(example(13,d),sides={x:0 for x in sides})
    from factory_table_size import counterbore_text,validate_size,table_sides,reconcile
    usertext='<MOD-DIAM> <hw-thruholedia> <hw-thru>\r\n<HOLE-SPOT><MOD-DIAM> <hw-cbdia> <HOLE-DEPTH> <hw-cbdepth>'
    linked=counterbore_text(usertext)
    assert counterbore_text(linked)==linked and counterbore_text(linked,rear=False)==usertext
    assert linked.replace('背面','')==usertext and linked.count('背面')==1
    shown='<MOD-DIAM> 10 完全贯穿\r\n<HOLE-SPOT><MOD-DIAM> 18 <HOLE-DEPTH> 12'
    tagged=shown.replace('<HOLE-SPOT>','背面<HOLE-SPOT>')
    assert validate_size(tagged,rear=True) and validate_size(shown,rear=False)
    reject(lambda:counterbore_text(tagged))
    reject(lambda:counterbore_text(usertext.replace('<hw-cbdepth>','12')))
    reject(lambda:validate_size('背面'+shown,rear=True))
    reject(lambda:validate_size(tagged,rear=False))
    reject(lambda:validate_size(shown,rear=True))
    reject(lambda:validate_size(tagged.replace('背面','背面背面'),rear=True))
    common=dict(view='U',table=True,kind='cb',cb=18,cb_depth=12,d=10,pilot=None,
                thread=None,thread_depth=None)
    pack={'groups':[dict(common,rims=[6,9],count=2,reverse=True),
                    dict(common,rims=[2],count=1,reverse=False)]}
    sides=table_sides(pack,{'B6':9,'B7':6,'A1':2},'U')
    assert sides=={'B6':True,'B7':True,'A1':False}
    sheet={1:shown,2:shown,3:shown}
    def readtab():return ({1:'A1',2:'B7',3:'B6'},{1:1,2:2,3:2},sheet.copy())
    def edittab(r,last):
        assert r==2 and last==3
        sheet[r]=tagged
        return usertext,linked
    reject(lambda:reconcile(readtab,edittab,sides,verify_only=True))
    reject(lambda:reconcile(readtab,edittab,{**sides,'B6':False}))
    assert reconcile(readtab,edittab,sides)==dict(checked=2,groups=1,edited=1)
    assert not reconcile(readtab,None,sides,verify_only=True)['edited']
    sheet[2]=shown
    assert reconcile(readtab,edittab,sides)['edited']==1
    # A merged Size cell keeps the raw underlying value in its hidden rows.
    # It has exactly one displayed direction, and existing variables must survive a second read.
    from unittest.mock import patch
    import factory_table_pm as pm
    table_obj=object()
    with patch.object(pm,'_read',lambda tb:(*readtab(),{})):
        members={'B6':9,'B7':6,'A1':2}
        native=pm.snapshot(table_obj,members,[])
        assert native['anchors']=={'A1':'A1','B7':'B7','B6':'B7'}
        reject(lambda:pm.snapshot(table_obj,{'A1':2,'C7':6,'B6':9},[]))
        assert sheet[3]==shown and '背面'not in sheet[3]
        def select_size(doc,tb,owner,first,last):
            return 1,2,usertext if first==1 else linked
        with patch.object(pm,'_select',select_size),patch.object(pm,'_accept',lambda *args:None):
            expected=[dict(tags=('A1',),raw=usertext,shown=shown),
                      dict(tags=('B7','B6'),raw=linked,shown=tagged)]
            out=pm.apply(None,table_obj,pack,members,'U',verify_only=True)
            assert out['counterbores']==expected and out['edited']==0 and out['checked']==2
            assert out['counterbore_tags_checked']==3 and '未验证后续改模联动' in out['scope']
            assert pm.read_linked(None,table_obj,pack,members,'U',owner=None)==expected
        with patch.object(pm,'_select',lambda *args:(1,2,tagged)),patch.object(pm,'_accept',lambda *args:None):
            reject(lambda:pm.read_linked(None,table_obj,pack,members,'U',owner=None))
    # A literal depth can agree today while ceasing to follow the model tomorrow.
    blind=('<MOD-DIAM> <hw-diam> <HOLE-DEPTH> <hw-depth>\r\n'
           '背面<HOLE-SPOT><MOD-DIAM> <hw-cbdia> <HOLE-DEPTH> <hw-cbdepth>')
    evaluated=('<MOD-DIAM> 6.60 <HOLE-DEPTH> 16\r\n'
               '背面<HOLE-SPOT><MOD-DIAM> 11 <HOLE-DEPTH> 6.80')
    group=dict(common,kind='blind_cb',d=6.6,pilot=16,cb=11,cb_depth=6.8,
               reverse=True,count=1,rims=[23])
    assert content(group,evaluated)
    assert pm._size_header('大小') and pm._size_header('<FONT size=3.5>大小')
    assert not pm._size_header('其他大小')
    assert counterbore_text(blind)==blind
    explicit=blind.replace('<hw-diam>','<hw-holedia>').replace('<hw-depth>','<hw-holedepth>')
    assert counterbore_text(explicit)==explicit
    for malformed in (explicit.replace('<hw-holedepth>','16'),
                      blind.replace('<hw-depth>','16'),
                      blind.replace('<hw-depth>','<hw-cbdepth>'),
                      blind.replace('<hw-depth>','<hw-depth> 16'),
                      blind.replace('<hw-diam>','<hw-cbdia>'),
                      blind.replace('<hw-cbdepth>','<hw-depth>'),
                      blind.replace('<hw-cbdia>','11 <hw-cbdia>'),
                      blind.replace('<hw-cbdepth>','<hw-cbdepth><hw-thru>'),
                      blind.replace('<hw-diam>','<hw-tapdrldia>'),
                      linked.replace('<hw-thru>','').replace('<hw-cbdia>','<hw-thru><hw-cbdia>')):
        reject(lambda:counterbore_text(malformed))
    def check_native(raw,shown=evaluated,g=group):
        snapshot=({1:'K2'},{1:1},{1:shown},{1:('60','48')})
        with patch.object(pm,'_read',return_value=snapshot), \
             patch.object(pm,'_select',return_value=(1,2,raw)), \
             patch.object(pm,'_accept'),patch.object(pm,'_insert') as insert:
            result=pm.apply(None,table_obj,dict(groups=[g]),{'K2':23},'U',verify_only=True)
            insert.assert_not_called()
            return result['counterbore_tags_checked']
    assert check_native(blind)==1
    assert check_native(blind+' 远端',evaluated+' 远端')==1
    literal=blind.replace('<hw-depth>','16')
    assert set(pm.counterbore_issues(group,literal,evaluated))=={'变量'}
    assert set(pm.counterbore_issues(dict(group,pilot=22),literal,evaluated))=={'变量','显示值'}
    assert set(pm.counterbore_issues(group,blind+' 远端 远端',evaluated+' 远端 远端'))=={'方向'}
    assert set(pm.counterbore_issues(group,blind.replace('背面',''),evaluated.replace('背面','')))=={'方向'}
    assert set(pm.counterbore_issues(group,literal+' 远端 远端',evaluated+' 远端 远端'))=={'方向','变量'}
    reject(lambda:check_native(explicit.replace('<hw-holedepth>','16')))
    reject(lambda:check_native(linked))
    reject(lambda:check_native(blind,g=dict(group,cb=None)))
    reject(lambda:check_native(blind+' 远端 远端',evaluated+' 远端 远端'))
    reject(lambda:check_native(blind,g=dict(group,pilot=19)))
    assert check_native(blind,evaluated.replace('16','19'),dict(group,pilot=19))==1
    assert check_native(blind.replace('背面',''),evaluated.replace('背面',''),dict(group,reverse=False))==1
    reject(lambda:check_native(blind,evaluated.replace('背面',''),dict(group,reverse=False)))
    reject(lambda:check_native(blind.replace('<hw-depth>','16').replace('背面',''),
                               evaluated.replace('背面',''),dict(group,reverse=False)))
    # Do not add a rear prefix to a cell whose pilot depth is already detached.
    bad=blind.replace('背面','').replace('<hw-depth>','16')
    snapshot=({1:'K2'},{1:1},{1:evaluated.replace('背面','')},{})
    with patch.object(pm,'_read',return_value=snapshot),patch.object(pm,'_select',return_value=(1,2,bad)), \
         patch.object(pm,'_accept'),patch.object(pm,'_insert') as insert:
        reject(lambda:pm.apply(SimpleNamespace(IsOpenedReadOnly=False),table_obj,dict(groups=[group]),
                               {'K2':23},'U',owner=lambda doc:1))
        repeated=' 远端 远端'
        snapshot[2][1]+=repeated
        with patch.object(pm,'_select') as select:
            reject(lambda:pm.apply(SimpleNamespace(IsOpenedReadOnly=False),table_obj,dict(groups=[group]),
                                   {'K2':23},'U',owner=lambda doc:1))
            select.assert_not_called()
        insert.assert_not_called()
    # Same side and same nominal values are insufficient for merging two operations.
    with patch.object(pm,'_read',return_value=({1:'K1',2:'K2'},{1:1,2:1},{1:evaluated,2:''},{})), \
         patch.object(pm,'_select',return_value=(1,2,blind)),patch.object(pm,'_accept'):
        groups=[group,dict(group,rims=[24])]
        reject(lambda:pm.read_linked(None,None,dict(groups=groups),{'K1':23,'K2':24},'U',owner=None))
    from factory_identity import IssuedDrawings,number,issue,revision_text
    assert revision_text('0')=='00' and revision_text(9)=='09'
    reject(lambda:revision_text('100'))
    reject(lambda:revision_text(False))
    assert number('00120某零件-工序3')=='00120'
    assert number('侧边顶紧块2.403050-3M8xM16')=='403050'
    assert number('定位块60100310-M12')=='60100310'
    reject(lambda:number('M8-20'))
    scan=dict(config='machined',faces=[{'j':12,'code':[4001,42]}],span=[10,20,30],wizards=[{'ThreadDepth':5}])
    with TemporaryDirectory()as folder:
        path=Path(folder)/'versions.json';db=IssuedDrawings(path)
        card=db.propose('00120板',scan)
        prior={'图号':'00120','名称':'00120板','版本':'00'}
        reject(lambda:db.accept(card,prior,verified=False))
        db.accept(card,prior,verified=True);assert db.save() and not db.save()
        db=IssuedDrawings(path)
        assert db.propose('00120板',{**scan,'path':'elsewhere'})['revision']=='00'
        scan['wizards'][0]['ThreadDepth']=7
        check=db.propose('00120板',scan)
        assert check['changed'] and check['revision']=='00'
        db.accept(check,prior,verified=True)
        assert db.save()
        scan['wizards'][0]['ThreadDepth']=8
        revised=db.propose('00120板',scan,revision='01')
        assert revised['changed'] and revised['revision']=='01' and db.propose('00120支承',scan)['revision']=='00'
        reject(lambda:db.accept(revised,prior,verified=True))
        db.accept(revised,{**prior,'版本':'01'},verified=True);assert db.save()
        assert IssuedDrawings(path).propose('00120板',scan)['revision']=='01'
        v9={**revised,'revision':'9'}
        assert issue('00120板',scan,previous=v9)['revision']=='09'
        other={**scan,'material':'test'}
        assert issue('00120板',other,previous=v9)['revision']=='09'
        assert issue('00120板',other,previous=v9,confirmed='00121')['revision']=='00'
        reject(lambda:issue('00120板',other,previous=v9,revision='08'))
        reject(lambda:issue('00120板',other,previous=v9,revision=100))
    route=[56.,130.,85.,132.]
    assert clearance(sc,'V',3,route)<0
    assert reroute(sc,'V',3,[44.,130.,24.,115.],[10.,115.])==[10.,115.]
    tap=dict(kind='tap',count=2,thread='M10',thread_depth=18,pilot=24,cb=None,cb_depth=None,reverse=False,d=8.5,table=False)
    good='2-M10<HOLE-DEPTH>18<MOD-DIAM>8.5<HOLE-DEPTH>24'
    assert content(tap,good)
    for bad in [good+'2',good.replace('18','17.4'),good.replace('2-','3-'),good+'通孔',good.replace('8.5','8.6')]:
        reject(lambda:content(tap,bad))
    ref=dict(kind='sleeve',count=2,thread=None,thread_depth=None,pilot=None,cb=None,cb_depth=None,reverse=False,d=36,table=False)
    assert content(ref,'2-<MOD-DIAM>36')
    reject(lambda:content(ref,'2-<MOD-DIAM>36 通孔'))
    ff0={1:{'ft':'test','code':[4003],'props':[0,0,0,0,0,1000,4,785.39816]},2:{'code':[4001],'props':[0,0,1]}}
    body={'bores':{'0':[[1,0]]}}
    geom={'G':{'V':{'7':[7,'c',0,0,2,360,0,0,0,[0,0,20]]}},'A':{'V':{'7':[1,2]}}}
    op=[dict(id=0,pilot=17,d=8,depth_axis=[0,0,1],feature='test',xyz=[0,0,0])]
    assert point_exits(ff0,body,geom,op)[0]['exit']==2
    geom['G']['V']['7'][9]=[1,0,20]
    assert not point_exits(ff0,body,geom,op)
    t=SimpleNamespace(CharHeight=.0035,WidthFactor=1.)
    ann=SimpleNamespace(GetName='d',GetType=4,GetTextFormat=lambda i:t,SetTextFormat=lambda *a:True,IsDangling=False)
    gs['9']=[9,'c',53.333333,130,3,360]
    step=dict(tag('d','h',[3,9],3.33),xy=[51.666667,26])
    call=lambda:compact_digits(dict(move=lambda *args:None,text=lambda ann:['10']),sc,{'V':SimpleNamespace(GetAnnotations=[ann])},[step])
    assert call() and not call() and t.CharHeight==.0035
    from factory_emit import arrow_hits
    line1=[0.,0.,12.,0.]
    assert list(arrow_hits(line1,[('dim',1,[3.5,-4.,3.5,4.])]))==[('dim',1)]
    assert not list(arrow_hits(line1,[('dim',1,[6.,-4.,6.,4.]),('edge',1,[.75,.4,.75,2.])]))
    from factory_loop import repair_layout
    line=[24.,92.]
    def read_frame():
        issues=[dict(code='leader',view='F',name='d',move=[21.,91.])] if line[0]==24. else []
        return dict(identity=['rim','value'],positions={'F':{'d':line[:]}},issues=issues)
    def move(k,n,xy):line[:]=xy
    assert repair_layout(read_frame,move)[1]['accepted']==1
    assert not repair_layout(read_frame,move)[1]['attempts']
    line[:]=[24.,92.]
    def break_link():
        a=read_frame()
        if line[0]!=24.:a['identity']=['wrong rim']
        return a
    assert not repair_layout(break_link,move)[1]['accepted'] and line==[24.,92.]
    import factory_joint as fj
    from native_weld import capture as weld_evidence
    from association_guard import AssociationError
    def reject_trial(f):
        try:f()
        except (ValueError,AssociationError):return
        raise AssertionError('焊缝异常未被检出')
    from factory_identity import configuration_properties
    evidence=dict(config='machining',substance='plain steel',weight=1.003,model_hash='v1')
    part_info=dict(config='machining')
    assert configuration_properties(part_info,evidence,'v1')['mass_kg']==1.003
    reject_trial(lambda:configuration_properties(dict(config='finish'),evidence,'v1'))
    reject_trial(lambda:configuration_properties(part_info,evidence,'v2'))
    def mating(pts,n,name):
        p=dict(normal=n,area=120.,loops=[dict(outer=True,edges=[
               [3001,a,b]for a,b in zip(pts,pts[1:]+pts[:1])])])
        return dict(planes=[p],name=name,bounds=[0,0,0,20,6,0])
    ring=[[0,0,0],[20,0,0],[20,6,0],[0,6,0]]
    plate=mating(ring,[0,0,1],'p')
    fin=mating(ring,[0,0,-1],'f')
    displaced=mating([[x+25,y,z]for x,y,z in ring],[0,0,-1],'out')
    across=mating([[x,y,z+.1]for x,y,z in ring],[0,0,-1],'gap')
    one,=fj.contacts([plate,fin,displaced,across])
    assert one['pair']==[0,1] and one['area']==120.
    mat=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.03,.07,0.,.25]
    assert fj.on_joint(one,ring[:2],mat,[32.,70.])
    assert fj.on_joint(one,[[6.,0.,0.],[6.,6.,0.]],mat,[31.5,71.])
    reject_trial(lambda:fj.on_joint(one,ring[:2],mat,[36.,70.]))
    reject_trial(lambda:fj.on_joint(one,[[0,0,5],[20,0,5]],mat,[32.,70.]))
    assert fj.matching([one,one])==2
    reject_trial(lambda:fj.matching([one,dict(one,ends=ring[:3])]))
    bodies=[SimpleNamespace(Name=k,GetBodyBox=plate['bounds'])for k in ['f','p']]
    part=SimpleNamespace(GetBodies2=lambda *args:bodies)
    assert fj.ordered_bodies(part,[plate,fin],lambda x:x,lambda x:x)==bodies[::-1]
    values=['','<WELD-FILL>','','','','','','','2']
    native=SimpleNamespace(GetText=lambda i:values[i-1],GetContour=lambda side:1,
               GetSymmetric=3,IsAttached=True,GetPeripheral=False,GetFieldWeld=1,
               GetProcess=True,GetProcessReference=False,GetStagger=False)
    marker=SimpleNamespace(GetSpecificAnnotation=native,IsDangling=False,GetLeaderCount=1)
    def capture_mark(ink):return weld_evidence(marker,lambda x:x,ink=ink)
    proof=dict(kind=8,detached=False,targets=[['edge','l']],tips=[[32.,70.]],
               weld=capture_mark(['<WELD-FILL>','2']))
    fj.verify_fillet(proof,2,[32.,70.])
    reject_trial(lambda:fj.verify_fillet(proof,2,[33.,70.]))
    reject_trial(lambda:fj.verify_fillet(proof,1,[32.,70.]))
    reject_trial(lambda:capture_mark(['2']))
    reject_trial(lambda:capture_mark(['<WELD-FILL>']))
    values[1]='FILL'
    reject_trial(lambda:capture_mark(['FILL','2']))
    from math import pi
    from factory_pattern import repeated_counterbores,paired_plain_holes
    from factory_table_size import through_pilot_text
    from factory_holes import center_datum,attach_model_fits,fit_suffix,specification
    def end(n,z,area,owner='base'):
        return dict(props=[0,0,n],ft=owner,code=[4001,area,[0,0,z,0,0,z]])
    def tube(x,d,z,stop,owner='pat'):
        return dict(props=[x,0,z,0,0,1000,d/2],rev=True,ft=owner,
                    code=[4002,pi*d*(stop-z),[x-d/2,-d/2,z,x+d/2,d/2,stop]])
    faces={0:end(-1,0,500),1:end(1,30,500),2:end(-1,5,pi*(16**2-6**2)/4,'pat'),
           3:tube(20,16,0,5),4:tube(20,6,5,30),5:tube(0,6,0,30,'drill'),6:tube(25,6,0,30)}
    scan={'features':[['pat','CirPattern']],'pattern_parents':{'pat':['cb','drill']},
          'bores':{'3':[[3,0],[3,2]],'4':[[4,2],[4,1]]}}
    seed=dict(wizard=True,kind='cb',d=6,cb=16,cb_depth=5,id=11,entry=0,exit=1,through=True,
              feature='cb',xyz=[0,0,0],depth_axis=[0,0,1],source='wizard')
    seen=set()
    other,=repeated_counterbores(scan,faces,[seed],seen)
    assert seen=={3,4} and other['xyz']==[20,0,0] and other['seed']==11
    assert not repeated_counterbores(scan,faces,[seed],seen)
    assert not repeated_counterbores(dict(scan,pattern_parents={'pat':['drill']}),faces,[seed],set())
    assert not repeated_counterbores(scan,faces,[dict(seed,cb_depth=4)],set())
    assert not repeated_counterbores(scan,{**faces,4:tube(20,6,5,29)},[seed],set())
    plain=dict(seed,kind='diameter',id=5,cb=None,cb_depth=None,feature='drill')
    copy=dict(plain,wizard=False,feature='pat',id=6,faces=[6],entry=1,exit=0,
              source='profile',xyz=[25,0,30],depth_axis=[0,0,-1])
    assert not paired_plain_holes(dict(scan,pattern_parents={}),faces,[plain,copy])
    assert paired_plain_holes(scan,faces,[plain,copy])==1 and copy['xyz']==[25,0,0] and copy['seed']==5
    native='<hw-threaddesc><HOLE-DEPTH><hw-threaddepth>\r\n<MOD-DIAM><hw-tapdrldia>'
    raw=native+'<HOLE-DEPTH><hw-tapdrldepth>'
    assert through_pilot_text(raw)==native+'通孔'==through_pilot_text(native+'通孔')
    reject(lambda:through_pilot_text(raw+' mm'))
    reject(lambda:through_pilot_text(raw.replace('<hw-threaddepth>','')))
    base=dict(table=False,kind='diameter',reverse=False,count=1,wizard=True,view='T',rims=[9],d=6,ids=[5])
    def limits(group):
        ctx=dict(located=[plain,dict(copy,feature='other')],groups=[group],issues=[])
        return attach_model_fits(ctx,[['drill','D',6,8,0,.012,'H7','']])
    g=limits(base)['groups'][0]
    assert specification(g)['fit']=='H7' and specification(g)['limits']==(0.,.012)
    assert fit_suffix(g,'<MOD-DIAM>6H7+0.0120通孔')=='<MOD-DIAM>6通孔'
    reject(lambda:fit_suffix(g,'<MOD-DIAM>6H7-0.0120通孔'))
    assert limits(dict(base,ids=[5,6]))['issues']
    assert 'fit' not in specification(dict(base,fit=None))
    assert specification(dict(base,fit=dict(code='',low=.01,high=.04)))['tol']==2
    def circle(j,d,x=0):return [j,'c',32+x,44,d,360,0,None,None,[x,0,0]]
    sg={'G':{'T':{'1':circle(1,6),'2':circle(2,104)}},'A':{'T':{'1':[0,5],'2':[0,7]}}}
    bore=dict(plain,rim=1,plane=0,view='T',table=True,thread=None)
    ff0={**faces,7:dict(tube(0,104,0,30),rev=False)}
    assert center_datum(sg,'T',ff0,[bore])['center']==[32,44]
    assert not bore['table'] and bore['kind']=='sleeve'
    sg['G']['T']['2']=circle(2,104,1)
    reject(lambda:center_datum(sg,'T',ff0,[dict(bore,table=True,kind='diameter')]))
    rows=[['tag','x','y','size'],['K1','-9.25','-9.25','M5 <HOLE-DEPTH> 7\nΦ4.2 通孔'],
          ['K2','9.25','9.25','M5 <HOLE-DEPTH> 7\nΦ4.2 <HOLE-DEPTH> 10']]
    def identify(pts):
        return ff.table_entries(rows,pts,[0,0],.5,'center',anchors={'K1':'K1','K2':'K1'})
    matched,classes=identify({1:(-4.623,-4.623),2:(4.623,4.623)})
    assert matched=={'K1':1,'K2':2} and classes==[(1,2,'底孔通孔')]
    reject(lambda:identify({1:(-4.621,-4.621),2:(4.623,4.623)}))
    reject(lambda:identify({1:(-4.623,-4.623),2:(-4.624,-4.624)}))
    return True
if __name__=='__main__':
    assert suite()
    print('fixture checks passed')
