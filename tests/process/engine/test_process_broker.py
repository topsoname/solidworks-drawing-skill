"""Run the common contract against this suite's own engine."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'contracts'))
try:
    from worker_contract import ReceiptTests, WorkerTests
finally:
    sys.path.pop(0)
