# Windows-MCP ExamClient screenshot patch

These files add a `Page.captureScreenshot` CDP fallback to Windows-MCP's screenshot path.

- `examclient_cdp.py` → copy to `...\windows_mcp\desktop\examclient_cdp.py`
- `screenshot.py` → replaces `...\windows_mcp\desktop\screenshot.py` (original kept as `screenshot.py.orig`; diff is `screenshot.patch`)
- `apply.ps1` → does both for the local install

After installing, restart Windows-MCP / Cherry Studio.
See `../WINDOWS-MCP-PATCH.md` for the details and test results.
