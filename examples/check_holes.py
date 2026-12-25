"""Print a synthetic hole review and the revised proposal as JSON. No CAD required."""
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/solidworks-drawing/scripts"))
from hole_example import compare


if __name__ == "__main__":
    result = compare()
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["draft_issues"] and not result["remaining_issues"] else 1)
