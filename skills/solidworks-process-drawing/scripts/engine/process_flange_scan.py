"""Read actual trim curves on coaxial steps with additional parallel cuts."""
from math import isfinite

from process_blank_scan import rim
from process_compare import _axis
from process_facets import _faces
from process_taper_stage import circle


def candidate(faces):
    if any(f['code'][0] not in (4001, 4002) for f in faces):
        return False
    planes = [f for f in faces if f['code'][0] == 4001]
    walls = [f for f in faces if f['code'][0] == 4002]
    if len(planes) < 3 or sum(not f.get('rev') for f in walls) < 2:
        return False
    axis = _axis(planes[0]['props'])
    if axis is None or any(_axis(f['props']) != axis for f in planes):
        return False
    if any(_axis(f['props'][3:6]) != axis for f in walls):
        return False
    return len({tuple(x for j, x in enumerate(f['props'][:3]) if j != axis)
                for f in walls if f.get('rev')}) >= 2


def traces(doc, scan, api):
    try:
        if not candidate(scan.faces):
            return {}
        solids = doc.GetBodies2(0, False) or ()
        if len(solids) != 1:
            return {}
        body, = solids
        lookup = _faces(scan.faces)
        rows = []
        for edge in api.call(body.GetEdges) or ():
            adj = scan.adj(edge)
            if len(adj) != 2 or len(set(adj)) != 2 or not set(adj) <= lookup.keys():
                return {}
            pair = [scan.faces[k] for k in adj]
            record = rim(edge, api)
            if 'mid' in record:
                arc = circle(edge, pair, api)
                if not arc:
                    return {}
                record.update(arc)
            rows.append(dict(record, supports=sorted(lookup[k] for k in adj)))
        mass = body.GetMassProperties(1.)
        if not rows or not mass or len(mass) < 5 or not all(isfinite(v) and v > 0 for v in mass[3:5]):
            return {}
        return dict(flange_edges=dict(volume_mm3=round(mass[3]*1e9, 8),
                                      area_mm2=round(mass[4]*1e6, 8),
                                      edges=sorted(rows, key=lambda e: (e['supports'], e['ends']))))
    except (TypeError, AttributeError, IndexError, KeyError, ValueError):
        return {}
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
        return {}
