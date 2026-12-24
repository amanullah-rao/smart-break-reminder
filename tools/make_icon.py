"""Draw the fixed Smart Break icon (the hourglass) into assets/. Needs pillow.
Run: python tools/make_icon.py

The icon is drawn by smart_break_icon.py, the same code that draws the live tray and taskbar icon.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import smart_break_icon  # noqa: E402

ASSETS = ROOT / "assets"


def main():
    ASSETS.mkdir(exist_ok=True)
    smart_break_icon.save_app_icons(ASSETS / "smart_break.ico", ASSETS / "smart_break.png")
    print(f"Saved icons to {ASSETS}")


if __name__ == "__main__":
    main()
