"""Make the source tree usable with python -m unittest discover -s tests."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]/'skills'/'solidworks-drawing'/'scripts'/'engine'
for directory in (HERE,SOURCE.parent,SOURCE):
    if str(directory) not in sys.path:
        sys.path.insert(0,str(directory))
