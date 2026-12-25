"""本机配置。输入、工艺、工作副本和日志都与源码分离。"""
from pathlib import Path
from types import SimpleNamespace
import json
import os
import sys

BASE = Path(__file__).resolve().parent
SKILL = BASE.parents[1]
DEFAULT_HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home())/"SolidworksProcessDrawing"
ROOT = Path(os.environ.get("SW_PROCESS_HOME") or DEFAULT_HOME).expanduser().resolve()
# Never consume design-side approvals, even when a custom directory is specified.
_DESIGN_DEFAULT = DEFAULT_HOME.with_name("SolidworksDrawing")
_DESIGN_HOME = Path(os.environ.get("SW_DRAWING_HOME") or _DESIGN_DEFAULT).expanduser().resolve()
for directory in (_DESIGN_DEFAULT.resolve(), _DESIGN_HOME, SKILL):
    if ROOT.is_relative_to(directory) or directory.is_relative_to(ROOT):
        raise ValueError("工艺工作目录应与设计工作目录和 Skill 源码隔离")
CONFIG = ROOT/"settings.json"
OPTIONS = json.loads(CONFIG.read_text("utf-8-sig")) if CONFIG.is_file() else {}
FORMATS = {"template": ".drwdot", "frame": ".slddrt", "standard": ".sldstd",
           "part_template": ".prtdot", "solidworks": ".exe", "plan": ".json"}
VIEWS = dict(R="*右视", F="*前视", L="*左视", B="*后视", U="*上视", D="*下视")
ENGLISH = dict(R="*Right", F="*Front", L="*Left", B="*Back", U="*Top", D="*Bottom")
FLAGS = ("journal_handoff", "optimize_startup", "clean_session_monitor", "clean_stale_monitors")


def find_sw():
    # 多版本安装时只按明确配置或已登记的 2021 路径选择。可在 setup 中另选版本。
    if os.name != "nt":
        return None
    import winreg
    for suffix in ("Setup", "Setup\\English", "General"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                "SOFTWARE\\SolidWorks\\SOLIDWORKS 2021\\" + suffix) as key:
                for value in ("SolidWorks Folder", "InstallDir", "SOLIDWORKS Folder"):
                    try:
                        p = Path(winreg.QueryValueEx(key, value)[0])/"SLDWORKS.exe"
                        if p.is_file():
                            return p.resolve()
                    except (FileNotFoundError, OSError):
                        pass
        except OSError:
            continue
    return None


def local(key, default=None):
    value = OPTIONS.get(key, default)
    if value is None or value == "":
        return None
    return Path(os.path.expandvars(str(value))).expanduser().resolve()


def validate_options(options):
    allowed = set(FORMATS) | set(FLAGS) | {"views", "language", "title_fields"}
    unknown = set(options) - allowed
    if unknown:
        raise ValueError("未知设置 " + ", ".join(sorted(unknown)))
    for key in FLAGS:
        if key in options and type(options[key]) is not bool:
            raise ValueError(key+" 请填写 true 或 false")
    if options.get("language", "zh") not in ("zh", "en"):
        raise ValueError("language 支持 zh / en，也可在 views 单独指定自定义命名")
    vw = options.get("views", {})
    if not isinstance(vw, dict) or not set(vw) <= set(VIEWS) or not all(
            isinstance(v, str) and v.strip() for v in vw.values()):
        raise ValueError("views 中请使用 R F L B U D 六个方向和实际视图名")
    for key, ext in FORMATS.items():
        if options.get(key):
            p = Path(os.path.expandvars(str(options[key]))).expanduser()
            if not p.is_absolute() or p.suffix.lower() != ext:
                raise ValueError(key + " 需要绝对路径与正确后缀 " + ext)
    if not isinstance(options.get("title_fields", {}),dict):
        raise ValueError("title_fields 需要对象")


validate_options(OPTIONS)
default_sw = None if OPTIONS.get("solidworks") else find_sw()
HOST = local("solidworks", default_sw) or ROOT/"unconfigured"/"SLDWORKS.exe"
INTEROP = HOST.parent/"api"/"redist"/"SolidWorks.Interop.sldworks.dll"
STOCK = Path(os.environ.get("PROGRAMDATA", str(ROOT)))/"SOLIDWORKS"/"SOLIDWORKS 2021"
_auto_frame = HOST.parent/"lang"/"chinese-simplified"/"sheetformat"/"a0 - gb.slddrt"
TEMPLATES = SimpleNamespace(
    template=local("template", STOCK/"templates"/"gb_a0.drwdot"),
    part_template=local("part_template", STOCK/"templates"/"gb_part.prtdot"),
    frame=local("frame", _auto_frame if not OPTIONS.get("template") and _auto_frame.is_file() else None),
    standard=local("standard"),
    views=dict(ENGLISH if OPTIONS.get("language") == "en" else VIEWS, **OPTIONS.get("views", {})))
PLAN = local("plan")
FAMILIES = ROOT/"families"


def check_paths(sample=False):
    needed = {"solidworks": HOST, "interop": INTEROP, "template": TEMPLATES.template}
    if sample:
        needed["part_template"] = TEMPLATES.part_template
    for k, p in (("frame", TEMPLATES.frame), ("standard", TEMPLATES.standard), ("plan", PLAN)):
        if p is not None:
            needed[k] = p
    errors = []
    if ROOT == SKILL or ROOT.is_relative_to(SKILL) or SKILL.is_relative_to(ROOT):
        errors.append("SW_PROCESS_HOME 应与 Skill 安装目录分开")
    if not TEMPLATES.template:
        errors.append("请在 setup 中选择工程图模板")
    if not (HOST.name.lower() == "sldworks.exe" and HOST.is_file()):
        errors.append("请用 setup --sw 指向本机 SLDWORKS.exe")
    for k,p in needed.items():
        if not p or not p.is_file() or p.is_symlink() or (k in FORMATS and p.suffix.lower()!=FORMATS[k]):
            errors.append(f"{k} 缺失或无效  {p}")
    if len(set(TEMPLATES.views.values())) != 6:
        errors.append("六个视图必须能分别识别")
    return errors


def dependencies(include_recipe=False):
    errors = check_paths()
    if errors:
        raise ValueError("\n".join(errors))
    templates = [p for p in (TEMPLATES.template, TEMPLATES.frame, TEMPLATES.standard) if p]
    logic = [HOST, INTEROP, SKILL/"AGENTS.md", SKILL/"SKILL.md"]
    logic += [p for p in (CONFIG,PLAN) if p is not None and p.is_file()]
    logic += [p for p in BASE.rglob("*") if p.is_file() and p.suffix.lower() in (".py",".cs",".ps1")]
    if include_recipe and FAMILIES.is_dir():
        logic += [p for p in FAMILIES.rglob("*") if p.is_file() and p.suffix.lower() in (".json",".sldprt",".slddrw")]
    return templates, logic
