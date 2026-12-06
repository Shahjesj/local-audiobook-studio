"""Take a screenshot of the Audiobook Studio GUI under Xvfb.

Usage:  xvfb-run -a python docs/take_screenshot.py [output.png]

Opens the GUI, loads the sample book so the chapter list is visible,
waits for the layout to settle, then captures the root window with
ImageMagick's `import` (falls back to `xwd` + convert).
"""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "screenshot.png"


def capture(out: Path) -> bool:
    try:
        import mss
        import mss.tools

        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[0])
            mss.tools.to_png(shot.rgb, shot.size, output=str(out))
        return out.exists() and out.stat().st_size > 10_000
    except Exception as e:
        print("screenshot failed:", e)
        return False


def main() -> int:
    import threading

    from audiobook_studio.gui import AudiobookApp

    app = AudiobookApp()
    sample = ROOT / "samples" / "the-lighthouse-keeper.md"
    app.after(600, lambda: app._load_book(str(sample)))

    def shot():
        time.sleep(1.2)
        app.update_idletasks()
        app.update()
        ok = capture(OUT)
        print("screenshot:", "ok" if ok else "FAILED", OUT)
        app.after(200, app.destroy)

    threading.Thread(target=shot, daemon=True).start()
    app.mainloop()
    return 0 if OUT.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
