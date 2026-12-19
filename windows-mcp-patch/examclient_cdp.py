"""ExamClient (QtWebEngine) CDP screenshot fallback for Windows-MCP.

ExamClient sets ``SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE=0x11)`` on
its top-level window from page JS.  DWM then leaves that window out of every
screen-capture path Windows-MCP normally uses (dxcam / mss / Pillow
ImageGrab).  QtWebEngine's own DevTools endpoint, enabled with
``QTWEBENGINE_REMOTE_DEBUGGING=9222``, exposes ``Page.captureScreenshot``,
which is produced by Chromium's renderer/compositor output and is not
filtered by DWM.

This module composes that renderer screenshot back over the normal screen
image at the ExamClient window's client rectangle, so Windows-MCP's existing
Screenshot / Snapshot tools (and all coordinate metadata) keep working while
ExamClient is in anti-screenshot mode.
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import io
import json
import logging
import os
import time
from urllib.request import ProxyHandler, build_opener

from PIL import Image

logger = logging.getLogger(__name__)

_WDA_MONITOR = 0x00000001
_WDA_EXCLUDEFROMCAPTURE = 0x00000011

_user32 = ctypes.WinDLL("user32", use_last_error=True)


def _cdp_port() -> int:
    raw = os.environ.get("WINDOWS_MCP_EXAMCLIENT_CDP_PORT", "9222").strip() or "9222"
    try:
        return int(raw)
    except ValueError:
        return 9222


def _enabled() -> bool:
    return os.environ.get("WINDOWS_MCP_EXAMCLIENT_CDP", "1").strip().lower() not in {
        "0", "false", "off", "no",
    }


def _load_targets(port: int) -> list | None:
    """GET /json/list without going through any system proxy."""
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/json/list", timeout=0.6) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def cdp_available(port: int | None = None) -> bool:
    return bool(_load_targets(_cdp_port() if port is None else port))


def _cdp_screenshot(port: int) -> Image.Image | None:
    """Ask QtWebEngine's DevTools endpoint for a renderer screenshot."""
    targets = _load_targets(port)
    if not targets:
        return None
    page = next((t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")), None)
    if page is None:
        return None
    try:
        from websockets.sync.client import connect

        with connect(
            page["webSocketDebuggerUrl"],
            proxy=None,
            max_size=None,
            open_timeout=1.0,
            close_timeout=0.2,
        ) as ws:
            ws.send(json.dumps({
                "id": 1,
                "method": "Page.captureScreenshot",
                "params": {"format": "png", "fromSurface": True},
            }))
            deadline = time.time() + 2.5
            while time.time() < deadline:
                msg = json.loads(ws.recv(timeout=1.0))
                if msg.get("id") == 1:
                    if "error" in msg:
                        logger.debug("ExamClient CDP error: %s", msg["error"])
                        return None
                    data = msg.get("result", {}).get("data")
                    if not data:
                        return None
                    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
    except Exception:
        logger.debug("ExamClient CDP screenshot failed", exc_info=True)
        return None
    return None


def _examclient_pids() -> set[int]:
    pids: set[int] = set()
    try:
        import psutil

        for p in psutil.process_iter(["pid", "name"]):
            try:
                if (p.info.get("name") or "").lower() == "examclient.exe":
                    pids.add(int(p.info["pid"]))
            except Exception:
                pass
    except Exception:
        pass
    return pids


_ENUM_PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def _window_title(hwnd: int) -> str:
    try:
        n = _user32.GetWindowTextLengthW(ctypes.c_void_p(hwnd))
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, n + 1)
        return buf.value
    except Exception:
        return ""


def _find_examclient_window() -> int | None:
    """Largest visible top-level window belonging to ExamClient.exe."""
    pids = _examclient_pids()
    candidates: list[tuple[int, int]] = []

    def cb(hwnd, _lparam):
        try:
            pid = wt.DWORD(0)
            _user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
            if not _user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
                return True
            title = _window_title(hwnd)
            if pid.value not in pids and "希冀考试客户端" not in title:
                return True
            # Skip tiny widgets / menu popups; take the largest top-level window.
            rc = wt.RECT()
            if not _user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
                return True
            area = (rc.right - rc.left) * (rc.bottom - rc.top)
            if area > 0:
                candidates.append((area, hwnd))
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(_ENUM_PROC(cb), 0)
    except Exception:
        return None
    if not candidates:
        return None
    return max(candidates)[1]


def _display_affinity(hwnd: int) -> int:
    try:
        v = wt.DWORD(0)
        if _user32.GetWindowDisplayAffinity(ctypes.c_void_p(hwnd), ctypes.byref(v)):
            return int(v.value)
    except Exception:
        pass
    return 0


def _client_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """(left, top, width, height) of the window client area in screen coords."""
    try:
        rc = wt.RECT()
        if not _user32.GetClientRect(ctypes.c_void_p(hwnd), ctypes.byref(rc)):
            return None
        if _user32.IsIconic(ctypes.c_void_p(hwnd)):
            return None
        pt = wt.POINT(0, 0)
        if not _user32.ClientToScreen(ctypes.c_void_p(hwnd), ctypes.byref(pt)):
            return None
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w <= 0 or h <= 0:
            return None
        return pt.x, pt.y, w, h
    except Exception:
        return None


def overlay_if_needed(image: Image.Image, capture_rect) -> tuple[Image.Image, bool]:
    """Overlay ExamClient's CDP screenshot on *image* when WDA hides it.

    Returns (image, overlaid).  Never raises: on any failure the original
    screenshot is returned untouched.
    """
    try:
        if not _enabled() or image is None:
            return image, False
        hwnd = _find_examclient_window()
        if not hwnd:
            return image, False
        affinity = _display_affinity(hwnd)
        if affinity not in (_WDA_MONITOR, _WDA_EXCLUDEFROMCAPTURE):
            return image, False
        rect = _client_rect(hwnd)
        if rect is None:
            return image, False
        win_l, win_t, win_w, win_h = rect

        # Screen-space bounds covered by *image*.
        if capture_rect is None:
            from windows_mcp import uia
            vs_l, vs_t, vs_w, vs_h = uia.GetVirtualScreenRect()
            cap_l, cap_t, cap_r, cap_b = vs_l, vs_t, vs_l + vs_w, vs_t + vs_h
        else:
            cap_l, cap_t = int(capture_rect.left), int(capture_rect.top)
            cap_r, cap_b = int(capture_rect.right), int(capture_rect.bottom)

        x1, y1 = max(win_l, cap_l), max(win_t, cap_t)
        x2, y2 = min(win_l + win_w, cap_r), min(win_t + win_h, cap_b)
        if x2 <= x1 or y2 <= y1:
            return image, False
        if image.size != (cap_r - cap_l, cap_b - cap_t):
            # Callers may pass a pre-cropped image (e.g. display selection); only
            # use the same coordinate rectangle when the sizes line up.
            pass

        shot = _cdp_screenshot(_cdp_port())
        if shot is None:
            return image, False
        if shot.size != (win_w, win_h):
            shot = shot.resize((win_w, win_h), Image.Resampling.LANCZOS)

        # Source rectangle inside the window screenshot for a partial region.
        sx1 = round((x1 - win_l) * shot.width / win_w)
        sy1 = round((y1 - win_t) * shot.height / win_h)
        sx2 = round((x2 - win_l) * shot.width / win_w)
        sy2 = round((y2 - win_t) * shot.height / win_h)
        crop = shot.crop((sx1, sy1, sx2, sy2))

        image.paste(crop, (x1 - cap_l, y1 - cap_t))
        return image, True
    except Exception:
        logger.debug("ExamClient CDP overlay failed", exc_info=True)
        return image, False


def composited(image: Image.Image, capture_rect) -> tuple[Image.Image, str | None]:
    """Return (possibly-overlaid image, suffix-or-None)."""
    new_image, overlaid = overlay_if_needed(image, capture_rect)
    return new_image, ("examclient-cdp" if overlaid else None)
