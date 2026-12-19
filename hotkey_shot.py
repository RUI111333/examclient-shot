#!/usr/bin/env python3
"""Global-hotkey screenshot for ExamClient (QtWebEngine CDP).

Press the hotkey (default Ctrl+Alt+F9) -> run shot.mjs against the engine's
DevTools port -> save <Desktop>/shot-YYYYMMDD-HHMMSS.png -> beep.

Stdlib only. Run via start-hotkey.ps1 (or: python hotkey_shot.py).
With the default --launch, a not-yet-running ExamClient is started with
QTWEBENGINE_REMOTE_DEBUGGING=<port> so the CDP endpoint exists.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
import winreg

HERE = Path(__file__).resolve().parent
SCREENSHOT_DIR = Path(os.environ.get("EXAMCLIENT_SHOT_DIR") or
                       Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop")
DEFAULT_EXE = r"C:\Program Files\ExamClient\ExamClient.exe"
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(msg: str) -> None:
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        (HERE / "logs").mkdir(exist_ok=True)
        with open(HERE / "logs" / "hotkey.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def parse_hotkey(spec: str) -> tuple[int, int]:
    """'ctrl+alt+f9' -> (modifiers, virtual-key code)."""
    mods, vk = 0, None
    for part in re.split(r"[+\- ]+", spec.strip().lower()):
        if not part:
            continue
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in ("win", "windows"):
            mods |= MOD_WIN
        elif re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", part):
            vk = 0x6F + int(part[1:])
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part == "printscreen":
            vk = 0x2C
        else:
            raise SystemExit(f"不认识的快捷键片段: {part!r}")
    if vk is None:
        raise SystemExit(f"快捷键没有主键: {spec!r} (例: ctrl+alt+f9)")
    return mods, vk


def cdp_ready(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=0.8) as r:
            return r.status == 200
    except Exception:
        return False


def examclient_running() -> bool:
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ExamClient.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, text=True, errors="ignore", timeout=10)
        return "ExamClient.exe" in r.stdout
    except Exception:
        return False


def apply_user_debug_env(port: int) -> None:
    """ExamClient self-elevates via ShellExecuteW("runas") at startup.

    A UAC-elevated child does NOT inherit environment variables that were only
    set in our own process (or Popen env=).  HKCU\\Environment is rebuilt for
    the elevated token, so write the two QtWebEngine debug settings there.
    """
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "QTWEBENGINE_REMOTE_DEBUGGING", 0, winreg.REG_SZ, str(port))
            winreg.SetValueEx(k, "QTWEBENGINE_CHROMIUM_FLAGS", 0, winreg.REG_SZ,
                              f"--no-proxy-server --disable-gpu --remote-debugging-port={port}")
        try:
            ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x001A, 0, ctypes.c_wchar_p("Environment"), 0x0002, 2000, None)
        except Exception:
            pass
        log(f"已写用户环境变量 QTWEBENGINE_REMOTE_DEBUGGING={port}（UAC 提权后仍可见）")
    except OSError as e:
        log(f"写用户环境变量失败: {e!r}（可能仍可用同进程 env 启动）")


def launch_examclient(port: int, exe: str) -> bool:
    if cdp_ready(port):
        log(f"CDP 已在 127.0.0.1:{port} 就绪")
        return True
    if examclient_running():
        log("ExamClient 在运行，但没有这个调试端口。请先手动关掉它，再重跑本程序。")
        return False
    if not Path(exe).is_file():
        log(f"找不到 ExamClient: {exe}")
        return False
    apply_user_debug_env(port)
    env = os.environ.copy()
    env["QTWEBENGINE_REMOTE_DEBUGGING"] = str(port)
    env["QTWEBENGINE_CHROMIUM_FLAGS"] = f"--no-proxy-server --disable-gpu --remote-debugging-port={port}"
    log(f"带 QTWEBENGINE_REMOTE_DEBUGGING={port} 启动 {exe} ...")
    try:
        subprocess.Popen([exe], cwd=str(Path(exe).parent), env=env)
    except OSError as e:
        log(f"启动失败: {e}")
        return False
    log("已启动。若 ExamClient 弹出「输入考试地址」或登录窗口，先把它填完进入考试；")
    log("  页面创建后才会开 9222 端口，届时会再显示「CDP 就绪」。")
    return True


def watch_cdp(port: int) -> None:
    was = False
    while True:
        now = cdp_ready(port)
        if now and not was:
            log(f"CDP 就绪: http://127.0.0.1:{port}/json/list — 现在可以按热键了")
        was = now
        time.sleep(1)


def find_node() -> str:
    node = shutil.which("node")
    if node:
        return node
    for c in (r"C:\Program Files\nodejs\node.exe",
              r"C:\Users\1\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"):
        if Path(c).is_file():
            return c
    raise SystemExit("找不到 node.exe，请把它加入 PATH")


def capture(port: int, outdir: Path, open_after: bool = False) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / f"shot-{datetime.now():%Y%m%d-%H%M%S}.png"
    i = 2
    while out.exists():
        out = outdir / f"shot-{datetime.now():%Y%m%d-%H%M%S}-{i}.png"
        i += 1
    cmd = [find_node(), str(HERE / "shot.mjs"), "--port", str(port), "--out", str(out)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="ignore", timeout=30)
    except subprocess.TimeoutExpired:
        log("截图超时（shot.mjs 30s 没返回）")
        return
    if r.returncode != 0:
        log("截图失败: " + (r.stderr.strip() or r.stdout.strip())[-800:])
        return
    log(f"已保存 {out} ({out.stat().st_size} bytes)")
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK)
    except Exception:
        pass
    if open_after:
        try:
            os.startfile(str(out))
        except OSError:
            pass


def get_clipboard_text() -> str | None:
    """Read CF_UNICODETEXT directly from the Windows clipboard."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    for _ in range(20):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return None
    try:
        h = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return None
        p = kernel32.GlobalLock(ctypes.c_void_p(h))
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel32.GlobalUnlock(ctypes.c_void_p(h))
    finally:
        user32.CloseClipboard()


def type_clipboard(port: int) -> None:
    """Ctrl+Alt+V: read clipboard text and insert it into the focused field via CDP."""
    if not cdp_ready(port):
        log("CDP 还没就绪，无法键入（先完成 ExamClient 登录，等出现「CDP 就绪」）。")
        return
    text = get_clipboard_text()
    if not text:
        log("剪贴板为空（或读不到文本）。")
        return
    cmd = [find_node(), str(HERE / "type.mjs"), "--port", str(port), "--stdin"]
    try:
        r = subprocess.run(cmd, input=text, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=30)
    except subprocess.TimeoutExpired:
        log("键入超时（type.mjs 30s 没返回）")
        return
    if r.returncode != 0:
        log("键入失败: " + (r.stderr.strip() or r.stdout.strip())[-800:])
        return
    log("已把剪贴板 %d 字键入当前焦点（%s）" % (len(text), r.stdout.strip().replace("\n", " | ")[-300:]))
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK)
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9222)
    ap.add_argument("--hotkey", default="ctrl+alt+f9")
    ap.add_argument("--type-hotkey", default="ctrl+alt+v")
    ap.add_argument("--outdir", default=str(SCREENSHOT_DIR))
    ap.add_argument("--examclient", default=DEFAULT_EXE)
    ap.add_argument("--no-launch", action="store_true", help="不要自动带调试端口启动 ExamClient")
    ap.add_argument("--open", action="store_true", help="截图后自动打开 PNG")
    ap.add_argument("--test-capture", action="store_true", help="直接截一张后退出（不注册热键）")
    a = ap.parse_args()

    outdir = Path(a.outdir)
    if not a.no_launch and not a.test_capture:
        if not launch_examclient(a.port, a.examclient):
            return 2
    if a.test_capture:
        capture(a.port, outdir, a.open)
        return 0

    mods, vk = parse_hotkey(a.hotkey)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if not user32.RegisterHotKey(None, 1, mods | MOD_NOREPEAT, vk):
        err = ctypes.get_last_error()
        log(f"RegisterHotKey 失败 (error {err})：{a.hotkey} 可能被别的程序占用了。")
        return 1
    log(f"热键已注册: {a.hotkey} -> 截图到 {outdir}  (Ctrl+C 退出)")
    tmods, tvk = parse_hotkey(a.type_hotkey)
    typed_hotkey = user32.RegisterHotKey(None, 2, tmods | MOD_NOREPEAT, tvk)
    if typed_hotkey:
        log(f"热键已注册: {a.type_hotkey} -> 把剪贴板文字键入 ExamClient 当前焦点输入框")
    else:
        log(f"RegisterHotKey 失败 (error {ctypes.get_last_error()})：{a.type_hotkey} 被占用，键入热键不可用。")
    threading.Thread(target=watch_cdp, args=(a.port,), daemon=True).start()

    msg = wt.MSG()
    try:
        while True:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == WM_HOTKEY:
                    if msg.wParam == 2:
                        log("键入热键触发 ...")
                        type_clipboard(a.port)
                    elif not cdp_ready(a.port):
                        log("CDP 还没就绪：ExamClient 可能还在「输入考试地址」/登录窗口——先填好进入考试，等出现「CDP 就绪」再按。")
                    else:
                        log("热键触发，截图 ...")
                        capture(a.port, outdir, a.open)
            time.sleep(0.03)
    except KeyboardInterrupt:
        log("退出")
    finally:
        user32.UnregisterHotKey(None, 1)
        user32.UnregisterHotKey(None, 2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
