"""Start the fixture workflow with its own profile and the shared geometry engine."""
from pathlib import Path
import runpy

if __name__ == '__main__':
    runpy.run_path(str(Path(__file__).resolve().parent / "skills" / "solidworks-fixture-drawing" / "scripts" / "run.py"),run_name="__main__")
