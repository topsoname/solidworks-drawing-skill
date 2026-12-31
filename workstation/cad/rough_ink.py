"""Paper-space SOLIDWORKS arrow check for a process drawing under review."""
from math import isfinite


def frame_finish(doc, call):
    """Read native finish symbols on the sheet or in its active format.

    SOLIDWORKS exposes template symbols separately from model-view marks.
    Keep the roughness slot distinct from sampling length and allowance.
    """
    result = []
    try:
        annotations = call(doc.GetFirstView.GetAnnotations) or ()
    except Exception:
        return result
    for ann in annotations:
        try:
            if ann.GetType != 7:
                continue
            sym = ann.GetSpecificAnnotation
            symbol = sym.GetSymbolType
            values = []
            for index in (5, 8, 9, 10):
                try:
                    text = str(sym.GetText(index) or '').strip()
                    if text:
                        values.append(text)
                except Exception:
                    continue
            if not values:
                display = call(ann.GetDisplayData)
                if display:
                    values = [str(display.GetTextAtIndex(i) or '') for i in range(display.GetTextCount)]
            result.append(dict(symbol=symbol, display=values))
        except Exception:
            continue
    return result


def _display(data):
    # Line coordinates in the API are metres. arrow_line_contacts expects
    # segments in paper mm but raw arrow records in metres.
    segs=[[v*1000. for v in data.GetLineAtIndex3(j)[4:10]]
          for j in range(data.GetLineCount)]
    arrows=[list(data.GetArrowHeadAtIndex2(j)) for j in range(data.GetArrowHeadCount)]
    if any(len(a)<9 or not all(map(isfinite,a[:9])) for a in arrows):
        raise ValueError('原生箭头读回不完整')
    if any(len(s)!=6 or not all(map(isfinite,s)) for s in segs):
        raise ValueError('尺寸线读回不完整')
    return {'dd':{'arrows':arrows,'segs':segs}}


def scan_view(view, call):
    from annotation_ink import arrow_line_contacts
    rows={}
    labels={}
    missing=0
    for ann in call(view.GetAnnotations) or ():
        if ann.GetType!=4 or ann.IsDangling:
            continue
        try:
            dd=call(ann.GetDisplayData)
            if not dd:
                missing+=1
                continue
            row=_display(dd)
            raw=''.join(str(dd.GetTextAtIndex(i) or '') for i in range(dd.GetTextCount))
            label=raw.replace('<MOD-DIAM>','Φ').replace('\r',' ').replace('\n',' ').strip()[:26]
            key=len(rows)
            labels[key]=(str(ann.GetName or key)[:32]+' '+label).strip()
            rows[key]=row
        except Exception:
            missing+=1
    hits=arrow_line_contacts(rows)
    return dict(measured=len(rows),missing=missing,
                crossings=[dict(arrow=labels[k],line=labels[l],segment=seg) for k,l,seg in hits[:24]])


def scan_sheet(doc,sheet,api):
    from drawing_review import _sheet_views
    result=[]
    for name,view in _sheet_views(doc,sheet).items():
        try:
            report=scan_view(view,api.call)
        except Exception:
            # Unreadable display data is not positive evidence of a collision.
            report=dict(measured=0,missing=1,crossings=[])
        result.append(dict(view=name,**report))
    return result
