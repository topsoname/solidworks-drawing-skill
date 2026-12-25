"""Start one local workstation server. Runs only on explicit launch."""
from pathlib import Path
import ctypes
import http.client
import json
import os
import subprocess
import sys
import time

root = Path(__file__).resolve().parent
home = Path(os.environ.get("DRAWING_PORTAL_HOME",root.with_name("workstation-data"))).resolve()
if not (home/"settings.json").is_file():
    raise SystemExit("请先执行 install.cmd")
port = int(json.loads((home/"settings.json").read_text("utf-8-sig"))["port"])
url = f"http://127.0.0.1:{port}/"
silent = "--no-browser" in sys.argv

def health():
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/api/health")
        result = conn.getresponse()
        data = json.loads(result.read(512))
        return result.status == 200 and data.get("site") == "rough-drawing" and data.get("ready") is True
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()

def start():
    if health():
        return
    cfg = json.loads((home / "settings.json").read_text(encoding="utf-8-sig"))
    if cfg["port"] != port or Path(cfg["station"]).resolve() != root:
        raise RuntimeError("工作站目录或端口与本机配置不符")
    env = {key: val for key, val in os.environ.items()
           if not key.startswith("CODEX_") or key == "CODEX_HOME"}
    env["DRAWING_PORTAL_HOME"] = str(home)
    # A console process group alone still ends with the launcher's Windows
    # job object. The web server belongs to this logon session, not the shell.
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    attached = ctypes.c_int(0)
    kernel = ctypes.windll.kernel32
    if not kernel.IsProcessInJob(ctypes.c_void_p(-1), None, ctypes.byref(attached)):
        raise ctypes.WinError()
    if attached.value:
        flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
    with (home / "server.log").open("ab") as log:
        proc = subprocess.Popen([cfg["node"], "--disable-warning=ExperimentalWarning", "server.mjs"],
            cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=flags)
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} server pid={proc.pid} launcher_in_job={attached.value}\n"
        log.write(line.encode("ascii"))
    for _ in range(90):
        if health():
            if proc.poll() is None:
                (home / "server.pid").write_text(str(proc.pid), encoding="ascii")
            return
        if proc.poll() is not None:
            break
        time.sleep(.25)
    raise RuntimeError("本机工作站暂未就绪，请查看 " + str(home / "server.log"))

if __name__ == "__main__":
    try:
        start()
        if not silent:
            os.startfile(url)
        else:
            print("ready", url)
    except Exception as exc:
        if silent:
            raise
        ctypes.windll.user32.MessageBoxW(0, str(exc), "工艺出图工作站", 0x10)
        sys.exit(1)
