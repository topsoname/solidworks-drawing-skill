"""Run the common contract against this suite's own engine."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'contracts'))
try:
    from bore_contract import BorePolicyTests, add_label, add_pitch, drilling
finally:
    sys.path.pop(0)
