# 自测记录 — 2026-12-15（当时截图路径为 shots/，已于 2026-12-18 全部迁到桌面 C:\Users\1\Desktop）

对象：`mock/examclient_mock.py`（复用 ExamClient 的 `_internal` PyQt6 / Qt 6.11.2 运行库做的最小 QtWebEngine 窗口）。
没有启动真实 ExamClient。

## 结果

| 步骤 | 结果 |
|---|---|
| `QTWEBENGINE_REMOTE_DEBUGGING=9222` 启动 mock | `http://127.0.0.1:9222/json/list` 返回 1 个 `type: page` target + `ws://127.0.0.1:9222/devtools/page/...` |
| 默认（WDA_NONE）`node shot.mjs --port 9222 --out shots/mock-off.png` | 成功，PNG 1250×875，53,564 B，页面内容完整 |
| 页面 JS `window.setAntiScreenshot(true)` | Python 日志：`SetWindowDisplayAffinity(0x41168, 0x11) -> True`，`GetWindowDisplayAffinity -> 0x11`，页面状态显示 `ON` |
| WDA ON 后 `node shot.mjs --port 9222 --out shots/mock-on.png` | 成功，PNG 1250×875，53,690 B，内容仍然完整（不是黑图） |
| 同时用普通 GDI 屏幕截图（Pillow `ImageGrab`，2560×1440） | 窗口区域均值 RGB ≈ (15,15,15)（全黑），center pixel (12,12,12) → WDA 对桌面捕获生效 |
| 页面 JS `window.setAntiScreenshot(false)` | affinity 回 `0x0`，同一 GDI 截图窗口区域均值 (185,193,199) → 恢复可见 |

## 对应的文件

- `shots/mock-off.png` — CDP 渲染层截图，WDA OFF。
- `shots/mock-on.png` — CDP 渲染层截图，WDA **ON**，内容仍可见（关键证据）。
- `shots/os-screen-wda-on.png` — 普通屏幕截图，WDA ON，窗口区域是黑的。
- `shots/os-screen-wda-off.png` — 普通屏幕截图，WDA OFF，正常显示。

## 复现

见 `README.md`，或直接跑 `.\selftest.ps1`。

## 热键版自测（2026-12-15 09:27）

- `hotkey_shot.py --port 9222 --hotkey ctrl+alt+f9 --no-launch` 启动，日志：`热键已注册: ctrl+alt+f9 ...`
- 用 `keybd_event` 模拟按下 Ctrl+Alt+F9 → 日志 `热键触发，截图 ...` → `已保存 ...\shots\hotkey\shot-20261215-092747.png (53564 bytes)`（与新截的 mock-off 一致）。
- `--test-capture` 也验证过，生成 `shot-20261215-092734.png`。
- 桌面快捷方式 `C:\Users\1\Desktop\ExamClient 热键截图.lnk` 实测：双击后 PowerShell 调起 `start-hotkey.ps1` → `hotkey_shot.py`，日志 `热键已注册` → 模拟 Ctrl+Alt+F9 → `shot-20261215-093016.png` 生成成功。

## 热键键入自测（2026-12-15 15:51）

- mock 的 `#answer` textarea focus 后：`node type.mjs --port 9222 --text "Hello 世界 123"` →
  `active: {"editable":true,"tag":"TEXTAREA","id":"answer",...}`，
  `inserted 12 chars via Input.insertText; field length now 12`；回读 `value == "Hello 世界 123"`，input 事件已更新字数。
- hotkey daemon 注册 `Ctrl+Alt+V` → `keybd_event` 模拟 → 日志 `键入热键触发 ... 已把剪贴板 21 字键入当前焦点`，
  回读 value 从 12 字变为 33 字（`Hello 世界 123Clipboard typed 中文 OK`）。
