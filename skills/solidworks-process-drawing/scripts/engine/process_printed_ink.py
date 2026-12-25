"""Read-back of dimensions, roughness values and straight-section letters in SW 2021."""
import re
from math import dist
from process_chain import fields, identifier, require
from process_ink_raster import NativeInk, _mm
from process_rough_radii import fingerprint


def _font(row,ht):
    font,base,ratio,bold,italic=row['font']
    require((font,base) in (('仿宋',3.5),('仿宋_GB2312',3.),('仿宋_GB2312',3.5)) and
            ht==base and ratio==1 and not bold and not italic,'原生字体、字高或宽度比例未校准')


def _mark(sheet,row):
    kind=row['kind']
    part='dimension' if kind==4 else 'finish'
    src=dict(role=part,name=identifier(row['name']),view=row['view'])
    require(row['visible']==1,'标注未显示')
    if kind==7 and not row['text'] and row.get('symbol')==2:
        return False   # No text on the material-removal-prohibited symbol.
    require(row['text'] and len(row['text'])==len(row['placement']),'原生文字与逐段位置数量不符')
    for i,((text,ht),(pt,angle)) in enumerate(zip(row['text'],row['placement'])):
        _font(row,ht)
        sheet.scan(dict(src,run=i+1),[text,ht,pt,angle])
    return True


def _section(sheet,proof,child,entry):
    """An unbent vertical cut. Never derive the letter from the localized view name."""
    parent=proof['views'][child]['parent']
    cut=proof['views'][parent]['section_lines']
    require(len(cut)==35 and all(_mm(n) for n in cut) and cut[0]==cut[2]==1 and
            abs(cut[34]-.0035)<.000001 and abs(cut[4]-cut[7])<.000001 and
            abs(cut[11]-cut[20])>.01,'需核实本次剖切线的画法、方向或字高')
    fields(entry,('name','display'),('letters',))
    tag,=[r for r in proof['auxiliary'] if r['view']==child and r['kind']==6
           and r.get('linked')=='<VLLABEL>' and r['visible']==1]
    require(tag['name']==entry['name'],'剖视标题关联不符')
    (text,ht,pt,angle),=entry['display']
    _font(tag,ht)
    require(re.fullmatch(r'([A-Z])-\1',text) and abs(angle)<.0001 and ht==3.5 and
            dist([pt[0]+3.0552,pt[1]+4.074],tag['position'][:2])<.03,'剖视标题、字号或定位不符')
    if 'letters' in entry:
        require(entry['letters']==[text[0]],'母视图剖切代号与剖视标题不符')
    src=dict(name=tag['name'],view=child,role='caption')
    sheet.scan(dict(src,run=1),entry['display'][0])
    for i,k in enumerate((10,19)):
        x,y=cut[k]*1000,cut[k+1]*1000
        end=cut[k+3]*1000
        top=y>cut[20 if k==10 else 11]*1000
        # The template centres each upright letter on the arrow shaft.
        # Verify the native text point too, including reversed arrows.
        expected=[x+(0. if end>x else -1.92686),y+(3.85373 if top else -1.28329)]
        actual=[1000*v for v in cut[28+3*i:30+3*i]]
        require(abs(cut[k+1]-cut[k+4])<.000001 and abs(abs(x-end)-6.35)<.01 and
                dist(actual,expected)<.03,'剖切字母已移动或箭头格式变化，须重取实际字位')
        base=[(x+end)/2-1.0184,y+(.45 if top else -3.55)]
        sheet.scan(dict(src,view=parent,role='cut',run=i+1),[text[0],ht,base,0.])


def evidence(proof,path,frame,*,sections=None):
    """Use a physical template border in mm, distinct from the usable space."""
    return dict(proof=proof,bitmap_sha256=fingerprint(path),frame=list(frame),
                sections=sections if sections is not None else {})


def review(data,path):
    """Single capture review. The release workflow still owns rebuilds and archiving."""
    base=dict(approved=False,released=False,complete=False,status='hold',checkpoints=[],runs=[])
    try:
        fields(data,('proof','bitmap_sha256','frame','sections'))
        proof=data['proof']
        require(fingerprint(path)==data['bitmap_sha256'],'原生图像与采集时摘要不符')
        require(re.fullmatch(r'[0-9a-f]{64}',proof['model']['sha256']),'模型摘要缺失')
        shape=proof['sheet']['properties'][5:7]
        require(len(shape)==2 and all(_mm(v) and v>0 for v in shape),'缺少原生图幅')
        sheet=NativeInk(path,data['frame'],[1000*n for n in shape])
        views=proof['views']
        sections={v for v,row in views.items() if row['type']==2}
        parents=[views[v]['parent'] for v in sections]
        require(set(parents)=={k for k,v in views.items() if v.get('section_lines')} and
                len(set(parents))==len(parents) and set(data['sections'])==sections,
                '母视图、剖切线和剖视标题需逐一对应')
        count=0
        for row in proof['records']+proof['auxiliary']:
            if row['kind'] not in (4,7) or row.get('visible')==3:
                continue
            try:
                require(row['view'] in views or (row['kind']==7 and row['view']==''),
                        '标注不在本张图的原生视图中')
                if _mark(sheet,row):
                    count+=1
            except (KeyError,ValueError,TypeError,IndexError,OverflowError) as exc:
                sheet.issues.append(dict(kind='display',name=row.get('name'),reason=str(exc)))
        for child in sorted(sections):
            try:
                _section(sheet,proof,child,data['sections'][child])
            except (KeyError,ValueError,TypeError,IndexError,OverflowError) as exc:
                sheet.issues.append(dict(kind='section',view=child,reason=str(exc)))
        require(fingerprint(path)==data['bitmap_sha256'],'校核中原生图像已更换')
        comparisons=sheet.compare()
        if not count:
            sheet.issues.append(dict(kind='empty',reason='未取得可读的原生尺寸或粗糙度数值'))
        return dict(base,complete=not sheet.issues,status='hold' if sheet.issues else 'review_only',
                    bitmap_sha256=data['bitmap_sha256'],model_sha256=proof['model']['sha256'],
                    pixels_per_mm=round(sheet.s,5),runs=sheet.runs,compared_glyphs=comparisons,
                    glyphs=sum(len(r['glyphs']) for r in sheet.runs),checkpoints=sheet.issues)
    except (KeyError,ValueError,TypeError,IndexError,OverflowError,OSError,ImportError) as exc:
        return dict(base,checkpoints=[dict(kind='capture',reason=str(exc))])


def live_sections(proof,views,call):
    """Obtain the caption display and the actual parent-view letters in one session."""
    children=[k for k,v in proof['views'].items() if v['type']==2]
    if not children:
        return {}
    from turret_proof import _display
    by_name={v.GetName2:v for v in views.values()}
    require(len(by_name)==len(views),'剖视图名重复')
    result={}
    for child in children:
        parent=proof['views'][child]['parent']
        target=by_name[child]
        source=by_name[parent]
        require(target.GetBaseView.GetName2==source.GetName2,'实际剖切母视图已改变')
        tag,=[r for r in proof['auxiliary'] if r['view']==child and r['kind']==6
               and r.get('linked')=='<VLLABEL>' and r['visible']==1]
        note,=[a for a in target.GetAnnotations or () if a.GetType==6 and
               a.GetName==tag['name'] and a.Visible==1 and not a.IsDangling]
        row=dict(kind=6)
        _display(note,row,call)
        display=[[s,h,pt,q] for (s,h),(pt,q) in zip(row['text'],row['placement'],strict=True)]
        letters=call(source.GetSectionLineStrings)
        result[child]=dict(name=tag['name'],display=display,
                           letters=[letters] if isinstance(letters,str) else list(letters or ()))
    return result


def final_readback(batch,capture,read):
    """Read displayed positions at the scale used to create the bitmap.

    Fitting the view can change the returned native text origins by a pixel
    without moving the annotation on paper. Capture before reading baselines.
    """
    try:
        path,frame=capture(batch.m)
    except Exception as exc:
        issue=dict(status='hold',approved=False,released=False,complete=False,runs=[],
                   checkpoints=[dict(kind='missing_bitmap',reason=str(exc))])
        proof,display=read()
        return proof,display,issue
    proof,display=read()
    ink=native_review(proof,batch.b.V,batch.api['call'],path,frame)
    return proof,display,ink


def native_review(proof,views,call,path,frame):
    try:
        sections=live_sections(proof,views,call)
        report=review(evidence(proof,path,frame,sections=sections),path)
        return dict(report,sections=sections)
    except Exception as exc:
        # COM capture errors must reach the same host as a collision.
        return dict(status='hold',approved=False,released=False,complete=False,runs=[],
                    checkpoints=[dict(kind='native_capture',reason=str(exc))])
