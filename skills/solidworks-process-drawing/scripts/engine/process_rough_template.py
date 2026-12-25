"""Identify the sheet frame and occupied title areas of a process template.

Measurements are in paper mm. A reference to the current drawing template,
standard, sheet format and title links is still required by the CAD host.
"""
from collections import defaultdict
from math import isfinite

from process_chain import fields, require


def _numbers(seq,n):
    require(isinstance(seq,(list,tuple)) and len(seq)==n and all(
        type(v) in (int,float) and isfinite(v) for v in seq),'图纸坐标项数或数值无效')
    return seq


def _box(points):
    p=list(points)
    require(p,'缺少图框或草图块线段')
    x,y=zip(*p)
    return [min(x),min(y),max(x),max(y)]


def _covers(outer,inner):
    return outer[0]<=inner[0]<=inner[2]<=outer[2] and outer[1]<=inner[1]<=inner[3]<=outer[3]


def _touches(a,b):
    return all(a[i]<b[i+2] and b[i]<a[i+2] for i in (0,1))


def _point(m,q):
    x,y,z=q
    return [round(1000*(m[i+9]+m[12]*(x*m[i]+y*m[i+3]+z*m[i+6])),4) for i in (0,1)]


def _lines(raw,matrix):
    """SW 2021 ISketch.GetLines, 7 entries per line, model units are metres."""
    m=_numbers(matrix,16)
    require(m[12]>0 and abs(m[2])+abs(m[5])+abs(m[11])<1.e-7 and
            abs(m[0]*m[4]-m[1]*m[3])>.99999,'图纸格式草图块不在图纸平面内')
    require(isinstance(raw,(tuple,list)) and len(raw) and not len(raw)%7,'原生草图缺少有效线段')
    for i in range(0,len(raw),7):
        row=_numbers(raw[i:i+7],7)
        yield _point(m,row[1:4])+_point(m,row[4:7])


def block_bounds(block):
    """Apply each instance transform, including its scale and base-point offset."""
    fields(block,('matrix','lines'),('sub','name','notes','angle','scale','pin','transform'))
    require(block.get('sub',0)==0,'图框包含嵌套块，须读取完整的子块投影')
    ext=_box(p for seg in _lines(block['lines'],block['matrix'])for p in (seg[:2],seg[2:]))
    require(ext[2]>ext[0] and ext[3]>ext[1],'图框块未形成完整占位')
    return ext


def _rails(segments):
    lines=[defaultdict(list),defaultdict(list)]
    for a,b,c,d in segments:
        if b==d and a!=c:
            lines[0][b].append(sorted((a,c)))
        elif a==c and b!=d:
            lines[1][a].append(sorted((b,d)))
    # Collinear splits, coincident copies and reversed segments do not
    # change the frame. Never bridge gaps in the measured endpoints.
    for axis in lines:
        for station,pieces in axis.items():
            joined=[]
            for a,b in sorted(pieces):
                if joined and a<=joined[-1][1]:
                    joined[-1][1]=max(joined[-1][1],b)
                else:
                    joined.append([a,b])
            axis[station]=joined
    return lines


def _rectangles(rails):
    h,v=rails
    def contains(spans,lo,hi):
        return any(a<=lo<hi<=b for a,b in spans)
    # Search by measured line positions, not by assumed margins or sheet size.
    for y,a in h.items():
        for t,b in h.items():
            if y>=t:
                continue
            columns=sorted(x for x,c in v.items() if contains(c,y,t))
            for i,x in enumerate(columns):
                for r in reversed(columns[i+1:]):
                    if contains(a,x,r) and contains(b,x,r):
                        yield [x,y,r,t]
                        break


def _outside_border(seg,frame):
    x,y,r,t=frame
    return all(q[0]<=x for q in (seg[:2],seg[2:])) or all(q[0]>=r for q in (seg[:2],seg[2:])) or (
        max(seg[1],seg[3])<=y or min(seg[1],seg[3])>=t)


def _area(rect):
    return (rect[2]-rect[0])*(rect[3]-rect[1])


def note_space(position,extent):
    """Conservative envelope relative to the real note's upper-left insertion."""
    x,y,z=_numbers(position,3)
    a,b,c,d,e,f=_numbers(extent,6)
    require(a<d and b<e and abs(z)<.002 and abs(c)<.002 and abs(f)<.002,
            '原生技术要求缺少图纸上的有效范围')
    require(x<d and y>b and abs(x-a)<(d-a)/2 and abs(y-e)<(e-b)/2,
            '技术要求应为左上定位的横排文字')
    left=min(x,a)
    top=max(y,e)
    return dict(size=[d-left,top-b],inset=[x-left,top-y])


def measure_form(*,paper,sheet_mm,segments,blocks,links,line_mm,margin_mm,notes=None):
    """Read a rectangular frame and a lower-right title table with attached blocks.

    The caller supplies the actual plotted width and a layout margin in mm.
    The latter is a placement preference, not a change to the template.
    """
    width,height=_numbers(sheet_mm,2)
    _numbers([line_mm,margin_mm],2)
    require(paper in ('A4','A3','A2','A1','A0') and min(width,height,line_mm,margin_mm)>0,
            '工艺图幅、线宽及纸面留白无效')
    require(isinstance(segments,(tuple,list)) and segments,'缺少本张模板的原生图框线')
    segs=[[round(v,4)for v in _numbers(s,4)]for s in segments]
    boxes=[q for q in _rectangles(_rails(segs)) if 0<q[0]<q[2]<width and 0<q[1]<q[3]<height]
    require(boxes,'未识别出完整图框')
    frame=max(boxes,key=_area)
    require(frame[0]<width/2<frame[2] and frame[1]<height/2<frame[3],
            '未能识别跨越纸张中心的完整图框')
    x,y,r,t=frame
    inside=[s for s in segs if not _outside_border(s,frame)]
    candidates=[q for q in boxes if q!=frame and q[1]==y and q[2]==r and _covers(frame,q)]
    require(candidates,'未能识别本模板的右下标题栏')
    title=max(candidates,key=_area)
    require(all(_covers(title,_box((s[:2],s[2:])))for s in inside),
            '图框内还有其他原生线段，须先纳入实际占位')
    fixed=[title]
    for block in blocks:
        box=block_bounds(block)
        if _covers(title,box) or not _touches(frame,box):
            continue
        require(_covers(frame,box),'附加块跨出内框，请核实实际纸面位置')
        if box not in fixed:
            fixed.append(box)
    fixed[1:]=sorted(fixed[1:])
    fields(links,('number','name','scale','category'))
    for kind,point in links.items():
        a,b=_numbers(point,2)
        target=fixed if kind=='category' else [title]
        require(any(_covers(area,[a,b,a,b])for area in target),'图框未覆盖标题栏关联字段 '+kind)
    floor=max(b[3]for b in fixed)
    pad=margin_mm
    field=[x+pad,floor+pad,r-pad,t-pad]
    require(field[0]<field[2] and field[1]<field[3],'图纸固定内容占满主视图区')
    result=dict(paper=paper,frame=frame,field=field,fixed=fixed,line_mm=line_mm)
    if notes is not None:
        result['note_space']=note_space(notes['position'],notes['extent'])
    return result


def _mm(values):
    return [round(x*1000.,6)for x in values]


def note_readback(note):
    """GetExtent gives sheet coordinates. Use GetPosition as the insertion point."""
    return dict(position=_mm(note.GetAnnotation.GetPosition),extent=_mm(note.GetExtent))


def _note_extent(note,call):
    """Check that GetExtent has caught up with the moved annotation."""
    ann=note.GetAnnotation
    display=call(ann.GetDisplayData)
    require(display and display.GetTextCount>0,'技术要求尚未产生实际文字')
    read=note_readback(note)
    note_space(**read)
    x,y,_=read['position']
    a,b,_,d,e,_=read['extent']
    lines=[]
    for i in range(display.GetTextCount):
        row=display.GetTextAtIndex(i)
        if not row.strip():continue
        lines.append(row)
        h=display.GetTextHeightAtIndex(i)*1000.
        u,v=_mm(display.GetTextPositionAtIndex(i))[:2]
        require(isfinite(h) and h>0 and abs(display.GetTextAngleAtIndex(i))<1.e-6,
                '技术要求必须横排且保留实际字高')
        # Baselines can be just below the ink extent; the middle of each
        # row must be within it and aligned with its real insertion point.
        require(abs(u-x)<.002 and abs(x-a)<h and abs(y-e)<h
                and u<d and b<v+h/2<e and v<y,'技术要求插入点、基线与文字范围不同步')
    require(lines and ''.join(''.join(lines).split())==''.join(note.GetText.split()),
            '技术要求原文与已显示行不一致')
    return read


def current_note(doc,note,*,api):
    """Retry a stale display once and keep the original sheet untouched."""
    call=api['call']
    try:
        return _note_extent(note,call)
    except ValueError:
        if 'redraw' in api:
            api['redraw'](doc)
        else:
            call(doc.GraphicsRedraw2)
        return _note_extent(note,call)


def _resolve(rows,property_keys):
    """Extract the position only. Retain the template's own font and linkage."""
    from re import sub
    marks={}
    for kind,key in property_keys.items():
        matches=[pos for text,pos in rows if sub(r'^(?:<FONT\b[^>]*>)*','',text).strip()==key]
        require(len(matches)==1,'需要唯一的标题栏关联字段 '+kind)
        marks[kind]=matches[0]
    return marks


def native_form(doc,paper,*,api,margin_mm,property_keys,notes=None):
    """Measure a loaded named process template in its dedicated scratch document.

    The native host verifies sheet size, path, approved drafting standard,
    exact file identity, links and typography. It creates no label here.
    """
    from process_rough_scale import print_widths
    api['require_copy'](doc)
    require(doc.GetEditSheet and len(doc.GetSheetNames)==1,'请从单张工作副本的编辑图纸状态读取模板')
    sheet=doc.GetCurrentSheet
    props=sheet.GetProperties2
    require(props[4],'请检查当前工艺模板的投影制式')
    widths=print_widths(doc.Extension)
    if notes is not None:
        notes=current_note(doc,notes,api=api)
    call=api['call']
    call(doc.EditTemplate)
    try:
        sketch=sheet.GetTemplateSketch
        require(sketch is not None and not doc.GetEditSheet,'模板草图不可用')
        m=list(sketch.ModelToSketchTransform.ArrayData)
        unit=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]
        require(len(m)>=13 and all(abs(x-y)<1.e-9 for x,y in zip(m,unit)),
                '模板草图坐标与图纸坐标有偏移')
        segments=[]
        for seg in sketch.GetSketchSegments or ():
            if seg.GetType==0 and not seg.ConstructionGeometry:
                a,b=seg.GetStartPoint2,seg.GetEndPoint2
                segments.append(_mm([a.X,a.Y,b.X,b.Y]))
        blocks=[]
        for inst in sketch.GetSketchBlockInstances or ():
            data=inst.Definition.GetSketch
            blocks.append(dict(lines=list(data.GetLines or ()),
                               matrix=list(inst.BlockToSketchTransform.ArrayData),
                               sub=len(data.GetSketchBlockInstances or ())))
        rows=[(q.PropertyLinkedText,_mm(q.GetAnnotation.GetPosition)[:2])
              for q in doc.GetFirstView.GetNotes or () if q.GetAnnotation.Visible==1]
        links=_resolve(rows,property_keys)
        return measure_form(paper=paper,sheet_mm=_mm(props[5:7]),segments=segments,blocks=blocks,
                            links=links,line_mm=widths['line_mm'],margin_mm=margin_mm,notes=notes)
    finally:
        call(doc.EditSheet)
        require(doc.GetEditSheet,'无法返回正常工程图编辑状态')
