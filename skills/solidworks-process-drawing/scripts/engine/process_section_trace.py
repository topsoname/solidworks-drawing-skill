"""Optional coaxial edge evidence in one read-only model session."""
from math import isclose, isfinite, pi

from process_facets import _faces
from process_taper_stage import circle


def rings(doc, scan, api, *, rough_turning=False):
    """Retain solid end disks for a rough shaft or a blind recess when requested."""
    if not scan.faces or any(f['code'][0] not in (4001, 4002, 4003, 4005) for f in scan.faces):
        return {}
    if not rough_turning and not any(f['code'][0] == 4002 and f.get('rev') for f in scan.faces):
        return {}
    try:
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
            face_pair = [scan.faces[k] for k in adj]
            ring = circle(edge, face_pair, api)
            if not ring or abs(ring['sweep']-360) > 1e-6:
                return {}
            curve = api.call(edge.GetCurve)
            p = api.call(edge.GetCurveParams3)
            length = curve.GetLength3(api.call(p.UMinValue), api.call(p.UMaxValue))*1000
            if not isclose(pi*ring['diameter'], length, abs_tol=1e-6):
                return {}
            rows.append(dict(ring, supports=sorted(lookup[k] for k in adj),
                             circumference_mm=round(length, 8)))
        mass = body.GetMassProperties(1.)
        if not rows or not mass or len(mass) < 5 or not all(isfinite(x) and x > 0 for x in mass[3:5]):
            return {}
        return dict(section_rings=dict(volume_mm3=round(mass[3]*1e9, 8),
                                       area_mm2=round(mass[4]*1e6, 8),
                                       edges=sorted(rows, key=lambda r: (r['center'], r['diameter']))))
    except (TypeError, AttributeError, IndexError, KeyError, ValueError):
        return {}
    except Exception as exc:
        if type(exc).__name__ not in ('com_error', 'COMError'):
            raise
        return {}
