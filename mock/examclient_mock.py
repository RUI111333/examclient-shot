"""Mimic of ExamClient: a PyQt6 / QtWebEngine window whose page JS toggles
SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE), default off.

The real app is PyQt6 6.11 + Qt 6.11.2 (QtWebEngineCore) under
C:\\Program Files\\ExamClient. This demo reuses its bundled Qt DLLs so the
behaviour (and the CDP endpoint) matches.
"""
import ctypes
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INTERNAL = Path(r"C:\Program Files\ExamClient\_internal")

if str(ROOT / "vendor") not in sys.path:
    sys.path.insert(0, str(ROOT / "vendor"))
if str(INTERNAL) not in sys.path:
    sys.path.insert(0, str(INTERNAL))
if INTERNAL.is_dir():
    os.add_dll_directory(str(INTERNAL / "PyQt6" / "Qt6" / "bin"))

from PyQt6.QtCore import QObject, pyqtSlot, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMainWindow  # noqa: E402
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PyQt6.QtWebChannel import QWebChannel  # noqa: E402

WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
user32 = ctypes.windll.user32


def set_display_affinity(hwnd: int, flag: int) -> bool:
    ok = bool(user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), ctypes.c_uint(flag)))
    print(f"[mock] SetWindowDisplayAffinity({hwnd:#x}, {flag:#x}) -> {ok}", flush=True)
    return ok


def get_display_affinity(hwnd: int) -> int:
    val = ctypes.c_uint(0)
    if not user32.GetWindowDisplayAffinity(ctypes.c_void_p(hwnd), ctypes.byref(val)):
        return -1
    return val.value


HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>ExamClient 模拟 (QtWebEngine)</title>
<style>
  html,body{margin:0;height:100%;font-family:"Microsoft YaHei",sans-serif;background:#f5f7fb;color:#17263c}
  header{background:#1f4e8c;color:#fff;padding:18px 28px;font-size:26px;font-weight:700}
  main{padding:28px;font-size:20px;line-height:1.8}
  .card{background:#fff;border:2px solid #1f4e8c;border-radius:10px;padding:22px;margin:18px 0}
  .secret{font-size:34px;font-weight:800;color:#b00020}
  .swatch{display:inline-block;width:160px;height:60px;background:#0a7d3b;color:#fff;text-align:center;line-height:60px;border-radius:8px}
  button{font-size:18px;padding:10px 18px;margin-right:10px}
  #state{font-weight:700}
</style></head>
<body>
<header>ExamClient 模拟页 — 渲染层截图测试</header>
<main>
  <div class="card">机密试题：<span class="secret">1 + 1 = 2 ？</span></div>
  <div class="card"><span class="swatch">COLOR-01</span> 这是一块用于对比的色彩标记。</div>
  <p>防截图（WDA_EXCLUDEFROMCAPTURE）状态：<span id="state">OFF</span></p>
  <button id="toggle">切换防截图</button>
  <button id="off">关</button>
  <button id="on">开</button>
  <div class="card">
    <label for="answer">答题框（用来测键入）：</label>
    <textarea id="answer" style="width:100%;height:80px;font-size:18px;box-sizing:border-box"></textarea>
    <p>字数：<span id="count">0</span></p>
  </div>
</main>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<script>
let bridge = null, antiOn = false;
new QWebChannel(qt.webChannelTransport, function (channel) {
  bridge = channel.objects.bridge;
  window.__bridgeReady = true;
});
function show() { document.getElementById('state').textContent = antiOn ? 'ON' : 'OFF'; document.getElementById('state').style.color = antiOn ? '#b00020' : '#0a7d3b'; }
window.setAntiScreenshot = function (on) { antiOn = !!on; show(); if (bridge) bridge.setAntiScreenshot(antiOn); else console.log('no bridge'); };
document.getElementById('toggle').onclick = function () { window.setAntiScreenshot(!antiOn); };
document.getElementById('on').onclick = function () { window.setAntiScreenshot(true); };
document.getElementById('off').onclick = function () { window.setAntiScreenshot(false); };
document.getElementById('answer').addEventListener('input', function () { document.getElementById('count').textContent = this.value.length; });
show();
</script>
</body></html>"""


class Bridge(QObject):
    def __init__(self, win):
        super().__init__()
        self.win = win

    @pyqtSlot(bool)
    def setAntiScreenshot(self, on):
        self.win.set_anti(on)


class MockExamClient(QMainWindow):
    def __init__(self):
        super().__init__()
        self.anti = False
        self.setWindowTitle("希冀考试客户端 - ExamClient 模拟 (QtWebEngine) — 防截图 OFF")
        self.resize(1000, 700)
        self.view = QWebEngineView(self)
        self.setCentralWidget(self.view)
        self.bridge = Bridge(self)
        self.channel = QWebChannel(self.view.page())
        self.channel.registerObject("bridge", self.bridge)
        self.view.page().setWebChannel(self.channel)
        self.view.setHtml(HTML)
        print("[mock] window created; hwnd is queried after show()", flush=True)

    def set_anti(self, on: bool):
        if on == self.anti:
            print(f"[mock] WDA already {'ON' if on else 'OFF'}", flush=True)
        self.anti = bool(on)
        hwnd = int(self.winId())
        set_display_affinity(hwnd, WDA_EXCLUDEFROMCAPTURE if self.anti else WDA_NONE)
        print(f"[mock] actual affinity now {get_display_affinity(hwnd):#x}", flush=True)
        self.setWindowTitle("希冀考试客户端 - ExamClient 模拟 (QtWebEngine) — 防截图 " + ("ON" if self.anti else "OFF"))

    def keyPressEvent(self, e):
        if e.key() == 0x01000004:  # Esc via PyQt6 enum is awkward; use raw value.
            self.close()


def main():
    app = QApplication(sys.argv)
    win = MockExamClient()
    win.show()
    print("[mock] shown, hwnd=" + hex(int(win.winId())), flush=True)
    if "--auto-on" in sys.argv:
        QTimer.singleShot(2500, lambda: win.set_anti(True))
    if os.environ.get("QTWEBENGINE_REMOTE_DEBUGGING"):
        print("[mock] QTWEBENGINE_REMOTE_DEBUGGING=" + os.environ["QTWEBENGINE_REMOTE_DEBUGGING"], flush=True)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
