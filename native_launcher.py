"""
Claude Code UI — Native Desktop Launcher
Uses pywebview (Edge WebView2) for a borderless native window experience.
"""
import sys
import time
import threading
from pathlib import Path

import uvicorn
import webview

from server import app

PORT = 3456


def start_server():
    """Start the FastAPI server in a background thread."""
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


def main():
    # Start server in daemon thread
    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()

    # Wait for server to be ready
    time.sleep(1.0)

    # Create native window
    window = webview.create_window(
        title="Claude Code UI",
        url=f"http://127.0.0.1:{PORT}",
        width=1400,
        height=900,
        min_size=(800, 500),
        confirm_close=True,
        text_select=True,
    )

    webview.start(debug=False)


if __name__ == "__main__":
    main()
