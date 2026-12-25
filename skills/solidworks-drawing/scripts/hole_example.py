"""Run a drawing review with synthetic data, no CAD or packages required.

The physical inventory stays fixed. Only the proposed drawing callouts change.
This exercise uses one confirmed pattern on one face. Real work also requires
checking the original geometry, process, references and the rebuilt drawing.
"""
from copy import deepcopy
from review_plan import example, review


def compare():
    # Three M5 holes have through pilots and partial threads. The draft omits
    # one occurrence and labels the other two as tapped through.
    plan = example()
    plan["callouts"] = [dict(members=["s1", "s2"], count=2,
                             bore=dict(diameter=4.2, end="through"),
                             thread=dict(size="M5", end="through"))]
    before = review(plan)

    # Use the physical groups returned by the checker, never the draft count.
    # Only this exercise's known layers are copied into the candidate.
    holes = {h["id"]: h for h in plan["holes"]}
    candidate = []
    for members in before["series"]:
        source = holes[members[0]]
        layers = {k: deepcopy(source[k]) for k in ("bore", "thread", "counterbore") if k in source}
        candidate.append(dict(members=members, count=len(members), **layers))
    after = review({**plan, "callouts": candidate})
    return dict(draft_issues=before["issues"], proposed_callouts=candidate,
                pitch_circle_mm=round(after["circles"][0]["circle"]["diameter"], 4),
                remaining_issues=after["issues"], manufacturing_approved=after["manufacturing_approved"])


def report():
    result = compare()
    missing = [i[1] for i in result["draft_issues"] if i[0] == "missing"]
    mismatched = [i[2] for i in result["draft_issues"] if i[0] == "layer_mismatch"]
    print("漏标孔 / Missing holes:", ", ".join(missing))
    print("螺纹终止条件有误 / Incorrect tap depth:", ", ".join(mismatched))
    for group in result["proposed_callouts"]:
        thread, pilot = group["thread"], group["bore"]
        print("建议 / Proposed:", group["count"], "x", thread["size"],
              "牙深 / thread depth", thread["depth"], "mm")
        print("底孔 / Pilot:", pilot["diameter"], "mm", pilot["end"])
    print("分布圆直径 / Pitch circle:", result["pitch_circle_mm"], "mm")
    print("复核余项 / Remaining issues:", len(result["remaining_issues"]))
    return bool(missing and mismatched and not result["remaining_issues"])
