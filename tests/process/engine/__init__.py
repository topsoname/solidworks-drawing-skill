"""Make the source tree usable with python -m unittest discover -s tests/process."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'skills'/'solidworks-process-drawing'/'scripts'/'engine'
for directory in (HERE,SOURCE.parent,SOURCE):
    if str(directory) not in sys.path:
        sys.path.insert(0,str(directory))
