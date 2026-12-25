"""Run a drawing review with synthetic data, no CAD or packages required.

The physical inventory stays fixed. Only the proposed drawing callouts change.
This exercise uses one confirmed pattern on one face. Real work also requires
checking the original geometry, process, references and the rebuilt drawing.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/solidworks-drawing/scripts"))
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
                remaining_issues=after["issues"], manufacturing_approved=False)


if __name__ == "__main__":
    result = compare()
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["draft_issues"] and not result["remaining_issues"] else 1)
