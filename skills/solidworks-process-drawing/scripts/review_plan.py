"""Check a local hole inventory, a proposed annotation list and narrow dimensions.

Standard library only. All distances are millimetres. Use --demo for a fictional
example; use --example to see the input schema. The input must come from a
separate model inspection; a list of drawing labels alone cannot prove coverage.
"""
import argparse
from copy import deepcopy
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(value, positive=False):
    need(type(value) in (float, int) and math.isfinite(value), "Expected a finite number")
    need(not positive or value > 0, "Expected a positive number")
    return float(value)


def key(item, field):
    value = item.get(field)
    need(isinstance(value, str) and value.strip(), f"Missing {field}")
    return value.strip()


def point(data):
    need(isinstance(data, (tuple, list)) and len(data) == 2, "Need two coordinates")
    return tuple(number(z) for z in data)


def termination(layer, allowable):
    end = key(layer, "end")
    need(end in allowable, "Unknown machining end condition")
    if end == "through":
        need(layer.get("depth") is None, "A through layer cannot carry a blind depth")
        return end, None
    return end, number(layer.get("depth"), True)


def process(item):
    """Do not infer thread end conditions from the pilot bore."""
    bore = item["bore"]
    diameter = number(bore["diameter"], True)
    end, depth = termination(bore, ("through", "blind"))
    thread = item.get("thread")
    counter = item.get("counterbore")
    tap = recess = None
    if thread is not None:
        form = key(thread, "size")
        state, length = termination(thread, ("through", "partial"))
        need(end == "through" or state != "through", "Through tap on blind bore")
        if depth is not None:
            need(length <= depth, "Thread deeper than its bore from the same start")
        tap = (form, state, length)
    if counter is not None:
        d = number(counter["diameter"], True)
        depth_cb = number(counter["depth"], True)
        need(d > diameter, "Counterbore must be wider than pilot")
        need(depth is None or depth_cb < depth, "Invalid counterbore depth")
        recess = (d, depth_cb)
    return diameter, end, depth, tap, recess


def pitch_circle(points, tolerance, origin=None):
    """Use a well-separated triple, then verify every point. Two holes need an axis."""
    points = [point(p) for p in points]
    tol = number(tolerance, True)
    need(len(points) >= 2, "Not enough centers")
    if origin is None:
        need(len(points) >= 3, "Two centers require an independently verified axis")
        a = points[0]
        b = max(points, key=lambda p: math.dist(a, p))
        dx, dy = b[0]-a[0], b[1]-a[1]
        area = lambda p: dx*(p[1]-a[1]) - dy*(p[0]-a[0])
        c = max(points, key=lambda p: abs(area(p)))
        need(abs(area(c)) > tol * math.hypot(dx, dy), "Unstable or collinear centers")
        ex, ey = c[0]-a[0], c[1]-a[1]
        ab, ac = dx*dx+dy*dy, ex*ex+ey*ey
        div = 2*area(c)
        center = (a[0]+(ab*ey-ac*dy)/div, a[1]+(dx*ac-ex*ab)/div)
    else:
        center = point(origin)
    rs = [math.dist(center, p) for p in points]
    radius = math.fsum(rs)/len(rs)
    need(radius > tol and max(abs(r-radius) for r in rs) <= tol, "Circle residual too large")
    angles = sorted(math.atan2(y-center[1], x-center[0]) % math.tau for x,y in points)
    gaps = [b-a for a,b in zip(angles,angles[1:]+[angles[0]+math.tau])]
    need(min(gaps)*radius > tol, "Duplicate angular station")
    uniform = max(abs(g-math.tau/len(points))*radius for g in gaps) <= tol
    return dict(center=list(center), diameter=2*radius, uniform=uniform,
                angles_deg=[round(math.degrees(a), 6) for a in angles])


def dimension_fit(item):
    """Keep readable digits between the witnesses even if the arrows must be outside."""
    length, ratio, ink, arrow, margin = (number(item[k], True) for k in
       ("span", "scale", "text_width", "arrow_length", "gap"))
    span = length * ratio
    return dict(paper_span=round(span, 6),
                digits="inside" if span >= ink+2*margin else "try_other_lane_or_end",
                arrows="outside" if span < 2*arrow+margin else "inside_if_clear")


def review(data):
    tol = number(data["resolution"], True)
    inventory, series, rings = {}, defaultdict(list), defaultdict(list)
    for h in data["holes"]:
        name = key(h, "id")
        need(name not in inventory, "Duplicate physical hole ID")
        surface, op = key(h, "entry"), key(h, "operation")
        ring = key(h, "ring") if "ring" in h else None
        xy, cut = point(h["xy"]), process(h)
        item = (surface, op, ring, cut)
        inventory[name] = item
        series[item].append(name)
        if ring is not None:
            rings[(surface, ring)].append((item, xy))
    if data.get("no_openings_confirmed") is True:
        need(not inventory and not data["callouts"] and
             (data.get("deferred_tapers") or data.get("paper_options")),
             "Hole-free stage conflicts with the supplied evidence")
    else:
        need(inventory, "Provide a physical hole inventory")
    inferred = []
    for (surface, ring), rows in sorted(rings.items()):
        origins = data.get("verified_axes", {}).get(surface, {})
        pitch = pitch_circle([p for _,p in rows], tol, origins.get(ring))
        # Interleaved oil or locating holes do not change a screw series' spacing.
        subsets = defaultdict(list)
        for item, xy in rows:
            subsets[item].append(xy)
        operations = []
        for item, pts in subsets.items():
            geom = pitch_circle(pts, tol, pitch["center"]) if len(pts) >= 2 else None
            operations.append(dict(operation=item[1], members=series[item],
                                   uniform=geom["uniform"] if geom else None))
        inferred.append(dict(entry=surface, ring=ring, circle=pitch, groups=operations))
    seen, issues = Counter(), []
    callouts = data.get("callouts", [])
    for i, label in enumerate(callouts, 1):
        members = label["members"]
        need(isinstance(members, list) and members and all(isinstance(n, str) for n in members),
             "Callout members must be a nonempty list of IDs")
        tags = set()
        if type(label["count"]) is not int or label["count"] != len(members):
            issues.append(["count", i])
        cut = process(label)
        for name in members:
            if name not in inventory:
                issues.append(["unknown", i, name])
                continue
            seen[name] += 1
            spec = inventory[name]
            tags.add(spec)
            if spec[-1] != cut:
                issues.append(["layer_mismatch", i, name])
        if len(tags) > 1:
            issues.append(["mixed_operations_or_faces", i])
    issues += [["missing", n] for n in inventory if not seen[n]]
    issues += [["repeated", n] for n in inventory if seen[n] > 1]
    result = dict(holes=len(inventory), series=list(series.values()), circles=inferred,
                  placement=[dimension_fit(d) for d in data.get("dimensions", [])],
                  issues=issues, manufacturing_approved=False)
    if any(k in data for k in ("deferred_tapers","paper_options","overall","diameter_notes","stage")):
        # The test harness exposes individual engine files. The installed
        # command finds them through the adjacent engine directory.
        try:
            from engine.process_rough_layout import stock_diameter, choose_sheet, stage_views, overall_dimensions
            from engine.drawing_rules import through_text
        except ModuleNotFoundError:
            from process_rough_layout import stock_diameter, choose_sheet, stage_views, overall_dimensions
            from drawing_rules import through_text
        if "overall" in data:
            spec=data["overall"]
            result["overall"]=overall_dimensions(spec["extents"],spec["measurements"],spec["bindings"])
        if "diameter_notes" in data:
            result["diameter_notes"]=[through_text(z["text"],z["bore_through"],z["tap_through"],
                                                     z.get("role","hole")) for z in data["diameter_notes"]]
        if "stage" in data:
            need("paper_options" in data and isinstance(data["stage"],dict),
                 "Current operation needs a view plan")
        if "deferred_tapers" in data:
            result["rough_straights"] = [
                stock_diameter(s["ends"], s["side_stock"], internal=s["internal"],
                               actual=s.get("actual")) for s in data["deferred_tapers"]]
        if "paper_options" in data:
            stage=data.get("stage")
            iso=data.get("keep_isometric",False)
            result["layout"] = choose_sheet(data["paper_options"],data["required_features"],
                                            keep_iso=iso,stage=stage)
            if stage is not None:
                result["view_review"]=stage_views(result["layout"],data["required_features"],stage,
                                                  keep_iso=iso)
    return result


def example():
    """Fictional points and process dimensions, independent of any CAD document."""
    spec = dict(bore=dict(diameter=4.2, end="through"),
                thread=dict(size="M5", end="partial", depth=8.5))
    holes = []
    for n, angle in enumerate((13, 133, 253), 1):
        a = math.radians(angle)
        xy = [round(38*math.cos(a), 6), round(38*math.sin(a), 6)]
        holes.append(dict(id=f"s{n}", entry="front", operation="fixture", ring="r",
                          xy=xy, **deepcopy(spec)))
    return dict(resolution=0.001, holes=holes,
                callouts=[dict(members=["s1", "s2", "s3"], count=3, **spec)],
                dimensions=[dict(span=21, scale=0.25, text_width=3.4, arrow_length=3, gap=0.4)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--example", action="store_true", help="Print a synthetic input")
    source.add_argument("--demo", action="store_true", help="Run the synthetic input")
    source.add_argument("--input", type=Path, help="Read local UTF-8 JSON")
    parser.add_argument("--details", action="store_true", help="Show local geometry and IDs")
    args = parser.parse_args()
    if args.example:
        print(json.dumps(example(), indent=2))
        return 0
    try:
        data = example() if args.demo else json.loads(args.input.read_text("utf-8-sig"))
        result = review(data)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        # Do not print arbitrary private input or paths on malformed documents.
        print("Invalid inventory:", type(exc).__name__, file=sys.stderr)
        return 2
    if args.demo:
        for item in result["circles"]:
            # Keep the fictional example readable without rounding user geometry.
            circle = item["circle"]
            circle["center"] = [round(x, 4) or 0.0 for x in circle["center"]]
            circle["diameter"] = round(circle["diameter"], 4)
            circle["angles_deg"] = [round(a, 4) for a in circle["angles_deg"]]
    display = result
    if not (args.details or args.demo):
        display = dict(holes=result["holes"], series=len(result["series"]),
                       circles=len(result["circles"]), issues=len(result["issues"]),
                       manufacturing_approved=False)
    print(json.dumps(display, indent=2, allow_nan=False))
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
