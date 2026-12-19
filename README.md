# ExamClient 渲染层截图（QtWebEngine / CDP）

> **简介**：ExamClient（QtWebEngine 全屏客户端）的渲染层截图与热键小工具 ——
> `WDA_EXCLUDEFROMCAPTURE` 防截图开启时用 CDP `Page.captureScreenshot` 截图；
> Ctrl+Alt+F9 截图，Ctrl+Alt+V 把剪贴板文字键入；附带 Windows-MCP 适配补丁。

ExamClient 是 PyQt6 + Qt 6.11.2 的 QtWebEngine 应用（`C:\Program Files\ExamClient\ExamClient.exe`）。

“渲染层截图”指从 Chromium 渲染器的合成输出取图，而不是向 Windows 要屏幕位图。
`SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` 只过滤 DWM 的桌面合成输出，
所以走 Chrome DevTools Protocol 的 `Page.captureScreenshot` 不受它影响。

## 仓库内容

- `hotkey_shot.py` — 常驻热键：Ctrl+Alt+F9 截图、Ctrl+Alt+V 把剪贴板文字键入当前焦点输入框
- `shot.mjs` / `type.mjs` — CDP 渲染层截图 / `Input.insertText` 输入
- `mock/` — 本地 ExamClient 模拟器（同一 QtWebEngine 形态，可自测）
- `windows-mcp-patch/` — Windows-MCP 的 CDP 截图合成补丁（`apply.ps1` 可安装）
- `WINDOWS-MCP-PATCH.md` / `TEST-REPORT.md` — 改动说明与实测记录
- `ExamClient 热键截图.lnk` — 桌面一键快捷方式（本机路径）

> 默认截图目录（2026-12-18 起）：直接放电脑桌面 `C:\Users\1\Desktop`（不建子文件夹）。
> 旧 `shots` 里已有的图已全部迁到桌面；`--out` / `--outdir` 仍可显式覆盖。

## 1. 让 QtWebEngine 开调试端口

启动前设环境变量（或传 `--webEngineArgs --remote-debugging-port=9222`）：

```powershell
.\start-with-debug.ps1 -Port 9222
```

等价于：

```powershell
$env:QTWEBENGINE_REMOTE_DEBUGGING = '9222'
Start-Process 'C:\Program Files\ExamClient\ExamClient.exe'
```

## 2. 截图

```powershell
node .\shot.mjs --port 9222 --list
node .\shot.mjs --port 9222 --out "$HOME\Desktop\examclient.png"
node .\shot.mjs --port 9222 --out "$HOME\Desktop\examclient-full.png" --full
node .\shot.mjs --port 9222 --eval "document.title"
```

- `shot.mjs` 只用 Node 24 内置的 `fetch` + `WebSocket`，无第三方依赖。
- `--full` 传 `captureBeyondViewport: true`（整页长图）。
- `--title` / `--url` 有多个 page target 时按关键词挑。
- `--eval` 在页面上下文执行 JS（可用于调页面自己的开关键）。
- 端口也可用 `--port=9222`。

## 3. 本地模拟

`mock/examclient_mock.py` 是相同 QtWebEngine 形态的模拟窗口：默认 `WDA_NONE`，
页面按钮经 QWebChannel 调 Python 的 `SetWindowDisplayAffinity(0x11)`。
它复用 ExamClient 的 PyQt6/Qt 6.11.2 DLL（`_internal`），不启动真实 ExamClient。

```powershell
.\mock\run-mock.ps1 -Port 9222
# 另一个终端：
node .\shot.mjs --port 9222 --out "$HOME\Desktop\mock-off.png"
node .\shot.mjs --port 9222 --eval "window.setAntiScreenshot(true)"
node .\shot.mjs --port 9222 --out "$HOME\Desktop\mock-on.png"
```

一键自测（起 mock → 截 OFF → 页面 JS 开 WDA → 截 ON → 关进程）：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\selftest.ps1
```

测过的结果见 `TEST-REPORT.md`：WDA ON 时普通 GDI 屏幕截图窗口区是全黑，
`shot.mjs` 的 `Page.captureScreenshot` 仍然拿到完整页面。

## 4. 热键版（常驻，一按就截）

```powershell
.\start-hotkey.ps1                    # 默认快捷键 Ctrl+Alt+F9，端口 9222
.\start-hotkey.ps1 -Hotkey "ctrl+shift+f9" -Port 9333
```

启动后它默认会带 `QTWEBENGINE_REMOTE_DEBUGGING=9222` 启动 ExamClient（已经开着但没有
调试端口时会提示先关掉它），然后注册系统全局热键。每按一次 Ctrl+Alt+F9：
自动跑 `shot.mjs` → 存到 `C:\Users\1\Desktop\shot-YYYYMMDD-HHMMSS.png` → 响一声。
按 Ctrl+C 退出。`--open` 可让截完自动打开图；`--no-launch` 不代劳启动 ExamClient。

如果用 `pythonw.exe` 跑（无控制台），日志写在 `logs\hotkey.log`。

**首次启动的坑**：ExamClient 会先弹「输入考试地址」/登录窗口（这时 QtWebEngine 还没创建，
9222 端口也不存在），而且它会自己 UAC 提尊重启（提权不继承临时环境变量）。
所以 `hotkey_shot.py` 现在会把 `QTWEBENGINE_REMOTE_DEBUGGING` 和
`QTWEBENGINE_CHROMIUM_FLAGS` 写进 `HKCU\Environment`，并**先注册热键、不等端口**；
你在 ExamClient 窗口里填好地址进入考试后，日志会出现 `CDP 就绪`，之后按热键即可。
另外 ExamClient 自己有「多屏检测」：系统有 2 个显示器时会直接弹框退出，测试前要只留一屏。

### 桌面快捷方式（一键）

桌面上的 `ExamClient 热键截图.lnk` 等价于上面的 `start-hotkey.ps1`：
双击 → 自动用 9222 端口启动 ExamClient → 看到 `热键已注册: Ctrl+Alt+F9` → 按 Ctrl+Alt+F9 截图。
会留一个 PowerShell 窗口，可最小化；关掉它/按 Ctrl+C 就停止热键。
同名的 `.lnk` 副本也在本目录。

## 5. 热键键入（页面禁止粘贴时用）

`Ctrl+Alt+V`：读 Windows 剪贴板 → 用 CDP `Input.insertText` 插到 ExamClient 当前焦点输入框。
先把光标点进答题框（让 `document.activeElement` 是它），再按 Ctrl+Alt+V。

```powershell
.\start-hotkey.ps1                 # 同时注册 Ctrl+Alt+F9 截图 / Ctrl+Alt+V 键入
node .\type.mjs --port 9222 --text "要输入的文字"
node .\type.mjs --port 9222 --file answer.txt
node .\type.mjs --port 9222 --text "xxx" --selector "#answer"
```

为什么不会被 ExamClient 拦：

- 不走 `Ctrl+V`，也不会触发页面的 `paste` 事件（`onpaste preventDefault` 拦不到）；
  `Input.insertText` 是 Chromium 的输入法式插入，页面只看到普通的 input 事件。
- 走的是 QtWebEngine 自己的 9222 调试连接，不经过它的窗口钩子。
  ExamClient 的低级键盘钩子只吞 Win 键；Ctrl+Alt+V 是 RegisterHotKey 的全局热键，不受影响。
- ExamClient 的 ProcessGuard 默认黑名单里没有 `node.exe` / `python.exe` / `powershell.exe`
  （`windowsterminal.exe` 在名单里——别在 Windows Terminal 里跑，用桌面快捷方式起的 powershell.exe 就行）。
- `Input.insertText` 不可用时 `type.mjs` 会自动退回「原生 value setter + input 事件」。
  若页面只认 keydown/keypress，再单独说，可加 `Input.dispatchKeyEvent` 逐字模式。

## 备注

- 这是 QtWebEngine 内部 DevTools 协议能力，只对已授权的测试/质检用途使用。
- Windows 10 2004 以前：`WDA_EXCLUDEFROMCAPTURE` 退化成 `WDA_MONITOR`（黑块）。
- 该路径需要能启动应用（或能加 `QTWEBENGINE_REMOTE_DEBUGGING`）；
  完全外部的普通截屏软件仍被 WDA 挡住。
