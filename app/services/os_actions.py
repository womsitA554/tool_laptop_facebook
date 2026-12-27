"""Windows OS helpers: Unicode clipboard, Explorer launcher, Windows Toast, Telegram, and image scanning."""

from __future__ import annotations

import ctypes
import html
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from ctypes import wintypes
from pathlib import Path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def copy_to_clipboard(text: str) -> tuple[bool, str]:
    """Copy UTF-16LE text directly to the Windows clipboard using Win32 API."""
    if sys.platform != "win32":
        return False, "Clipboard server-side chỉ hỗ trợ Windows."
    if not text:
        return False, "Nội dung trống, không thể copy."

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL

    raw = (text + "\0").encode("utf-16-le")
    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
    if not h_mem:
        return False, "Không thể cấp phát bộ nhớ clipboard."

    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        return False, "Không thể khóa bộ nhớ clipboard."

    ctypes.memmove(ptr, raw, len(raw))
    kernel32.GlobalUnlock(h_mem)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(h_mem)
        return False, "Không thể mở clipboard Windows (đang bị tiến trình khác giữ)."

    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, h_mem):
            kernel32.GlobalFree(h_mem)
            return False, "SetClipboardData thất bại."
        return True, "Đã copy bài viết vào Clipboard."
    finally:
        user32.CloseClipboard()


def open_folder_in_explorer(folder_path: str) -> tuple[bool, str]:
    """Open a local directory in Windows File Explorer if it exists."""
    cleaned = (folder_path or "").strip()
    if not cleaned:
        return False, "Laptop chưa gắn thư mục ảnh."
    path_obj = Path(cleaned)
    if not path_obj.exists() or not path_obj.is_dir():
        return False, f"Không tìm thấy thư mục ảnh: {cleaned}"
    if sys.platform != "win32":
        return False, "Mở Explorer chỉ hỗ trợ Windows."
    os.startfile(str(path_obj))
    return True, f"Đã mở thư mục ảnh: {cleaned}"


def list_images_in_dir(folder_path: str, limit: int = 30) -> list[str]:
    """Return sorted image filenames inside a local directory."""
    cleaned = (folder_path or "").strip()
    if not cleaned:
        return []
    path_obj = Path(cleaned)
    if not path_obj.exists() or not path_obj.is_dir():
        return []
    files = [
        p.name
        for p in sorted(path_obj.iterdir(), key=lambda item: item.name.lower())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    return files[:limit]


def send_windows_toast(title: str, message: str) -> bool:
    """Trigger a native Windows 10/11 Toast notification asynchronously."""
    if sys.platform != "win32":
        return False
    safe_title = html.escape(title)[:120]
    safe_msg = html.escape(message)[:240]
    ps_script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null; "
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
        f"$xml.LoadXml('<toast><visual><binding template=\"ToastText02\"><text id=\"1\">{safe_title}</text><text id=\"2\">{safe_msg}</text></binding></visual></toast>'); "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('ToolBanLaptopFB').Show($toast)"
    )
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        return True
    except OSError:
        return False


def send_telegram_message(bot_token: str, chat_id: str, text: str) -> tuple[bool, str]:
    """Send an optional Telegram reminder notification via Bot API."""
    token = (bot_token or "").strip()
    cid = (chat_id or "").strip()
    if not token or not cid:
        return False, "Thiếu Bot Token hoặc Chat ID Telegram."
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": cid, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if 200 <= resp.status < 300:
                return True, "Đã gửi nhắc nhở Telegram."
            return False, f"Telegram trả về mã {resp.status}."
    except urllib.error.URLError as exc:
        return False, f"Lỗi kết nối Telegram: {exc.reason}"
