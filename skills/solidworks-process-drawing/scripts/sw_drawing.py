"""Create or check one local SOLIDWORKS drawing. No file is uploaded.

Requires a dedicated, empty SOLIDWORKS session on Windows and pywin32.
The caller specifies its PID. This script never starts or quits SOLIDWORKS.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
from types import MethodType


class DrawingError(RuntimeError):
    pass


def require(test, message):
    if not test:
        raise DrawingError(message)


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1024 * 1024), b""):
            h.update(buf)
    return h.hexdigest()


def local_file(path, suffix):
    path = Path(path).expanduser().resolve(strict=True)
    require(path.is_file() and path.suffix.lower() == suffix, f"Expected a {suffix} file")
    return path


def get(obj, name):
    # Depending on the IDispatch type information, zero-argument COM methods
    # appear as either properties or bound methods in pywin32.
    value = getattr(obj, name)
    return value() if isinstance(value, MethodType) else value


def connect(pid):
    import pythoncom
    from win32com.client.dynamic import Dispatch
    require(pid > 0, "Supply the process ID of an empty SOLIDWORKS instance")
    table = pythoncom.GetRunningObjectTable()
    ctx = pythoncom.CreateBindCtx(0)
    enum = table.EnumRunning()
    while True:
        names = enum.Next(1)
        if not names:
            break
        try:
            label = names[0].GetDisplayName(ctx, None)
        except pythoncom.com_error:
            continue
        if label.lstrip("!").casefold() == f"solidworks_pid_{pid}":
            api = table.GetObject(names[0]).QueryInterface(pythoncom.IID_IDispatch)
            sw = Dispatch(api)
            require(get(sw, "GetProcessID") == pid, "Process identity changed")
            return sw
    raise DrawingError("Specified PID not available in this session's COM running object table")


def byref():
    import pythoncom
    from win32com.client import VARIANT
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def empty(sw):
    require(get(sw, "GetDocumentCount") == 0,
            "Use an empty instance. Close its documents yourself before running.")


def same_path(doc, expected):
    value = get(doc, "GetPathName")
    require(value and Path(value).resolve() == expected, "Unexpected document reference")


@contextmanager
def documents(sw, part, drawing):
    """A run owns only newly opened copies and its own new drawing."""
    empty(sw)
    old = sw.CommandInProgress
    new = []
    sw.CommandInProgress = True
    try:
        yield new
    finally:
        try:
            # Close the drawing before its part. Never call CloseAllDocuments.
            for doc in reversed(new):
                try:
                    if not get(doc, "GetPathName"):
                        sw.CloseDoc(get(doc, "GetTitle"))
                except Exception:
                    # A successful save may already have invalidated this handle.
                    pass
            for path in (drawing, part):
                obj = sw.GetOpenDocumentByName(str(path))
                if obj is not None:
                    same_path(obj, path)
                    sw.CloseDoc(get(obj, "GetTitle"))
        finally:
            sw.CommandInProgress = old
        empty(sw)


def open_readonly(sw, path, kind, config=""):
    err, warn = byref(), byref()
    # swOpenDocOptions_Silent | swOpenDocOptions_ReadOnly
    doc = sw.OpenDoc6(str(path), kind, 3, config, err, warn)
    require(doc is not None and not err.value and not warn.value,
            f"OpenDoc6 returned error={err.value}, warning={warn.value}")
    same_path(doc, path)
    require(get(doc, "IsOpenedReadOnly"), "Read-only open was not honored")
    return doc


def rebuild(doc):
    ok = doc.ForceRebuild3(False)
    require(ok and not doc.Extension.NeedsRebuild2, "SOLIDWORKS rebuild failed or remains pending")


def snapshot(doc, part, config, expected_count=None):
    """Keep the binding evidence in memory. Do not output private geometry."""
    require(len(get(doc, "GetSheetNames")) == 1, "Only single-sheet drawings are supported")
    sheet = get(doc, "GetCurrentSheet")
    props = get(sheet, "GetProperties2")
    first_angle = bool(props[4])
    width, height = props[5:7]
    require(width > 0 and height > 0, "Invalid sheet size")
    views, boxes, issues = {}, [], set()
    view = get(doc, "GetFirstView")  # pseudo-view representing the sheet
    while view is not None:
        owner = get(view, "GetName2")
        require(owner not in views, "Ambiguous view names")
        if views:
            ref = view.ReferencedDocument
            require(ref is not None, "Detached or unresolved view")
            same_path(ref, part)
            require(view.ReferencedConfiguration == config, "Configuration mismatch")
            scale = float(view.ScaleDecimal)
            box = tuple(round(float(x), 6) for x in get(view, "GetOutline"))
            x1, y1, x2, y2 = box
            require(math.isfinite(scale) and scale > 0 and x2 > x1 and y2 > y1,
                    "Invalid view size")
            if min(x1, y1) < 0 or x2 > width or y2 > height:
                issues.add("view_outside_sheet")
            for a, b, c, d in boxes:
                if min(c, x2) > max(a, x1) and min(d, y2) > max(b, y1):
                    issues.add("check_overlapping_view_outlines")
            boxes.append(box)
            identity = (config, round(scale, 9), box)
        else:
            identity = ("sheet", first_angle, round(width, 6), round(height, 6))
        items = []
        for ann in get(view, "GetAnnotations") or ():
            require(not get(ann, "IsDangling"), "A dangling annotation was detected")
            if get(ann, "GetType") != 4:  # swDisplayDimension
                continue
            display = get(ann, "GetSpecificAnnotation")
            require(not get(display, "GetOverride"), "A dimension has an overridden value")
            dim = display.GetDimension2(0)
            require(dim is not None, "Dimension is missing its model or drawing definition")
            signature = (get(ann, "GetName"), display.Type2, round(float(dim.SystemValue), 10),
                         int(dim.Tolerance.Type), bool(display.IsHoleCallout))
            items.append(signature)
        views[owner] = (identity, sorted(items))
        view = get(view, "GetNextView")
    require(boxes and (expected_count is None or len(boxes) == expected_count),
            "Unexpected number of model views")
    return views, sorted(issues)


def create(sw, part, drawing, template, config, projection, marked):
    with documents(sw, part, drawing) as new:
        doc = open_readonly(sw, part, 1, config)
        active = doc.ConfigurationManager.ActiveConfiguration.Name
        require(not config or active == config, "Requested part configuration is not active")
        draft = sw.NewDocument(str(template), 0, 0., 0.)
        require(draft is not None, "Unable to create a drawing from the supplied template")
        new.append(draft)
        sheet = get(draft, "GetCurrentSheet")
        first = bool(get(sheet, "GetProperties2")[4])
        require(projection == "template" or (projection == "first") == first,
                "Choose a template whose projection matches the requested drawing")
        make = draft.Create1stAngleViews2 if first else draft.Create3rdAngleViews2
        require(make(str(part)), "Standard projection failed")
        if marked:
            draft.ClearSelection2(True)
            # Entire model, dimensions marked for drawings only, all views, no duplicates.
            draft.InsertModelAnnotations3(0, 32768, True, False, False, False)
        rebuild(draft)
        state = snapshot(draft, part, active, 3)
        err, warn = byref(), byref()
        import pythoncom
        from win32com.client import VARIANT
        nothing = VARIANT(pythoncom.VT_DISPATCH, None)
        require(not drawing.exists(), "Refusing to overwrite a drawing")
        ok = draft.Extension.SaveAs(str(drawing), 0, 1, nothing, err, warn)
        require(ok and not err.value and not warn.value and drawing.is_file(),
                f"SaveAs returned error={err.value}, warning={warn.value}")
        same_path(draft, drawing)
    return active, state


def inspect_pair(sw, part, drawing, config):
    with documents(sw, part, drawing):
        # Open the drawing first. Preloading a same-named part can hide wrong references.
        doc = open_readonly(sw, drawing, 3)
        same_path(doc, drawing)
        rebuild(doc)
        first_model = get(get(doc, "GetFirstView"), "GetNextView")
        require(first_model is not None, "No model views")
        config = config or first_model.ReferencedConfiguration
        return config, snapshot(doc, part, config)


def verify(sw, part, drawing, config, baseline=None):
    hashes = [fingerprint(p) for p in (part, drawing)]
    config, current = inspect_pair(sw, part, drawing, config)
    require(baseline is None or baseline == current,
            "View or dimension data changed after save")
    # Test only a copy of the two files. No ZIP, preview or public artifacts.
    with tempfile.TemporaryDirectory(prefix="sw-local-check-") as tmp:
        pair = [Path(shutil.copyfile(p, Path(tmp) / p.name)).resolve() for p in (part, drawing)]
        _, moved = inspect_pair(sw, *pair, config)
        require(moved == current, "View or dimension data changed after relocation")
    require(hashes == [fingerprint(p) for p in (part, drawing)], "Verification changed a file")
    views, flags = current
    n = sum(len(items) for _, items in views.values())
    if not n:
        flags.append("no_dimensions")
    return dict(status="draft", views=len(views)-1, dimensions=n, reopened=True,
                relocated=True, review=flags, manufacturing_approved=False)


def execute(sw, args):
    empty(sw)
    source = local_file(args.part, ".sldprt")
    digest = fingerprint(source)
    require(not sw.GetDocumentDependencies2(str(source), True, True, False),
            "External references detected. Use a standalone part or a managed CAD workflow.")
    try:
        if args.mode == "check":
            drawing = local_file(args.drawing, ".slddrw")
            require(source.parent == drawing.parent, "Part and drawing must share a folder")
            return verify(sw, source, drawing, args.config)
        template = local_file(args.template, ".drwdot")
        output = Path(args.out).expanduser().resolve()
        output.mkdir(parents=True, exist_ok=False)
        part = output / source.name
        drawing = part.with_suffix(".SLDDRW")
        shutil.copyfile(source, part)
        require(fingerprint(part) == digest, "Source copy mismatch")
        config, state = create(sw, part, drawing, template, args.config, args.projection, args.marked)
        result = verify(sw, part, drawing, config, state)
        require(fingerprint(part) == digest, "Draft process altered its part copy")
        return result
    finally:
        require(fingerprint(source) == digest, "The source part changed during this run")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode", required=True)
    draft = sub.add_parser("draft", help="Create three projections and verify a new local pair")
    audit = sub.add_parser("check", help="Rebuild a local pair read-only and check portability")
    for p in (draft, audit):
        p.add_argument("--pid", type=int, required=True, help="Dedicated, empty SOLIDWORKS process")
        p.add_argument("--part", required=True)
        p.add_argument("--config", default="", help="Expected configuration, default active")
    draft.add_argument("--template", required=True, help="Your local .drwdot template")
    draft.add_argument("--out", required=True, help="New directory, must not exist")
    draft.add_argument("--projection", choices=["first","third","template"], default="template")
    draft.add_argument("--marked", action="store_true", help="Import dimensions marked for drawings")
    audit.add_argument("--drawing", required=True)
    args = cli.parse_args()
    try:
        import pythoncom
        pythoncom.CoInitialize()
        try:
            result = execute(connect(args.pid), args)
        finally:
            pythoncom.CoUninitialize()
    except (ImportError, ModuleNotFoundError):
        print("Windows with pywin32 is required.", file=sys.stderr)
        return 2
    except DrawingError as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 1
    except FileExistsError:
        print("STOP: Output already exists. Use a fresh folder.", file=sys.stderr)
        return 1
    except Exception as exc:
        print("STOP:", type(exc).__name__, "Check local inputs and CAD state.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit("工艺模块请用 process.py 的 stage 或 views 入口。")
