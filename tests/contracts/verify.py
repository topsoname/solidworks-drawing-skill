"""Run shared tests in a fresh interpreter per standalone skill, without CAD."""
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
SKILLS = ('solidworks-drawing', 'solidworks-process-drawing')


def check(skill):
    engine = HERE.parents[1]/'skills'/skill/'scripts'/'engine'
    sys.path[:0] = [str(engine), str(engine.parent), str(HERE)]
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern='*_contract.py')
    if not suite.countTestCases():
        raise RuntimeError('No shared tests found')
    result = unittest.TextTestRunner().run(suite)
    for name in ('desktop.broker', 'desktop_tasks', 'turret_bore_policy', 'drawing_review'):
        source = Path(sys.modules[name].__file__).resolve()
        if not source.is_relative_to(engine):
            raise RuntimeError(f'{name} loaded from another installation')
    return int(not result.wasSuccessful())


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] in SKILLS:
        raise SystemExit(check(sys.argv[1]))
    failed = False
    for name in SKILLS:
        print(name, flush=True)
        completed = subprocess.run([sys.executable, '-I', '-B', __file__, name])
        failed |= completed.returncode != 0
    raise SystemExit(int(failed))
