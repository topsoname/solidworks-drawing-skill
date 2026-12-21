"""Run the process drawing Skill from the checkout root."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().parent / 'skills/solidworks-process-drawing/scripts/run.py'),
               run_name='__main__')
