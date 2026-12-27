"""Launcher script that finds an open localhost port, opens the browser, and starts Uvicorn."""

from __future__ import annotations

import socket
import threading
import time
import webbrowser

import uvicorn

HOST = "127.0.0.1"
PREFERRED_PORT = 8765


def pick_port(preferred: int = PREFERRED_PORT) -> int:
    """Return preferred port if free, otherwise find an available ephemeral port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex((HOST, preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def open_browser_soon(url: str) -> None:
    """Open default browser slightly after Uvicorn binds."""
    time.sleep(1.1)
    webbrowser.open(url)


def main() -> None:
    port = pick_port()
    url = f"http://{HOST}:{port}"
    print(f"[Laptop Group Assistant] Dang khoi dong tai {url}")
    print("Nhan Ctrl+C de tat ung dung.")
    threading.Thread(target=open_browser_soon, args=(url,), daemon=True).start()
    uvicorn.run("app.main:app", host=HOST, port=port, log_level="info")


if __name__ == "__main__":
    main()
