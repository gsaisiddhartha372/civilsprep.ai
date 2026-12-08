"""Desktop entry point: opens the CivilsPrep.ai window."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _resource_dir() -> Path:
    # PyInstaller unpacks bundled files into sys._MEIPASS.
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) / "ui" if base else Path(__file__).resolve().parent.parent / "ui"


def build_html() -> str:
    """Inline the CSS and JS into one page so no local web server is needed."""
    ui = _resource_dir()
    html = (ui / "index.html").read_text(encoding="utf-8")
    css = (ui / "style.css").read_text(encoding="utf-8")
    js = (ui / "app.js").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="style.css">', f"<style>\n{css}\n</style>")
    html = html.replace('<script src="app.js"></script>', f"<script>\n{js}\n</script>")
    return html


def main() -> None:
    # Belt and braces: make sure no library phones home.
    os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost,::1")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

    import webview

    from .api import Api

    api = Api()
    window = webview.create_window(
        "CivilsPrep.ai - offline study assistant",
        html=build_html(),
        js_api=api,
        width=1200,
        height=820,
        min_size=(900, 640),
    )
    api._bind(window)
    webview.start(private_mode=True, debug="--debug" in sys.argv)


if __name__ == "__main__":
    main()
