# Windows-MCP × ExamClient 防截图 适配记录

修改时间：2026-12-15

## 问题

ExamClient 的页面 JS 会对顶层窗口调用 `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`。
Windows-MCP 现有的三个截图后端（dxcam / mss / Pillow ImageGrab）都走 DWM 桌面合成，
于是 ExamClient 窗口从 `Screenshot` / `Snapshot` 返回的图片里消失（不是黑块，而是没有它）。
但 QtWebEngine 的调试端口 (`QTWEBENGINE_REMOTE_DEBUGGING=9222`) 还在：
`Page.captureScreenshot` 来自 Chromium 渲染器合成输出，不受 DWM 过滤。

## 改动

文件：`D:\LocalAI\Windows-MCP\.venv\Lib\site-packages\windows_mcp\desktop\`

1. 新增 `examclient_cdp.py`
   - 读 `http://127.0.0.1:9222/json/list` 找 page target，经 `websockets` 发 `Page.captureScreenshot`；
   - 用 ctypes 找 ExamClient.exe 的最大可见顶层窗口，`GetWindowDisplayAffinity` 判断是否为
     WDA_MONITOR(0x1)/WDA_EXCLUDEFROMCAPTURE(0x11)；获取客户区 `GetClientRect` + `ClientToScreen`；
   - 把 CDP 截图按客户区大小缩放后贴回正常整屏截图的原位置（支持 `display=` / `region=` 的裁剪）。
2. 修改 `screenshot.py`（备份：`screenshot.py.bak-20261215-examcdp`）
   - 新增 `_finish_capture(image, capture_rect, backend_name)`；在 `capture()` 成功返回处
     与 pillow 最后兜底处调用，给 `screenshot_backend` 加后缀 `+examclient-cdp`。

开关环境变量：`WINDOWS_MCP_EXAMCLIENT_CDP=0` 可关闭；`WINDOWS_MCP_EXAMCLIENT_CDP_PORT` 改端口（默认 9222）。

## 实测（2026-12-15）

- 模拟 ExamClient（同一 QtWebEngine）：WDA ON 时 `windows_mcp.desktop.screenshot.capture(None)`
  返回 `BACKEND pillow+examclient-cdp`；5120×1600 全屏图里，ExamClient 窗口区域由原来的
  Chrome 新标签页（mean RGB 249,250,250）变成模拟页（mean 226,232,238，含“防截图状态 ON”）。
- WDA OFF（affinity 0）时不会叠加：backend 仍为普通 `pillow`。
- WDA ON 时单靠 `screenshot.capture` 原本只剩桌面底图（窗口消失），现在恢复可见。

## 使用注意

- 需要在 ExamClient 已带 9222 调试端口启动时才会生效——用桌面 `ExamClient 热键截图.lnk`
  / `start-hotkey.ps1` 启动即可（它们会写 `HKCU\Environment` 的两个 QTWEBENGINE 变量）。
- 修改后要重启 Windows-MCP / Cherry Studio 的 MCP 连接（旧进程还加载着旧模块）。
- 窗口被别的应用挡住时：叠加只画 ExamClient 的页面内容——按“它就在本座标”还原，
  不论 z-order。考试/测试时让 ExamClient 在前台即可。
