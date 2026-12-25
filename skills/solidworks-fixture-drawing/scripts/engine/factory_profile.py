"""Separate company fixture rule book; never reassign variables in the design module."""
import importlib.util,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
SHARED=HERE.parents[2]/'solidworks-drawing'/'scripts'/'engine'
if (HERE/'common'/'shop_rules.py').is_file():SHARED=HERE/'common'
if str(HERE) not in sys.path:sys.path.insert(0,str(HERE))
if str(SHARED) not in sys.path:sys.path.append(str(SHARED))
HOME=Path(os.environ.get('SW_FIXTURE_HOME')or Path(os.environ.get('LOCALAPPDATA') or Path.home())/'SolidworksFixtureDrawing').expanduser().resolve()
SCOPE='夹具二维图·加工配置'
MENU=HOME/'process-menu.json'
def _profile():
    spec=importlib.util.spec_from_file_location('_local_fixture_shop',SHARED/'shop_rules.py')
    shop=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shop)
    if HOME==shop.ROOT or (HOME/'rules.json').resolve()==shop.BOOK.resolve():
        raise ValueError('工艺夹具规则须独立存放')
    shop.ROOT=HOME
    shop.BOOK=HOME/'rules.json'
    return shop
shop=_profile()
def status(model=None,configuration=None):
    return shop.status(SCOPE,model,configuration)
def save(model,packet,*,approved=False,derived=False):
    return shop.save(SCOPE,model,packet,approved=approved,derived=derived)
def menu(size=4):
    from fixture_native import process_menu
    return process_menu(size,MENU)
