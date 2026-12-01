"""Source launcher; the packaged entry point will use the same main function."""
from pathlib import Path
import os
import sys
import traceback

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

if __name__ == "__main__":
    try:
        from aion_checklist.app import main
        raise SystemExit(main())
    except Exception:
        # pythonw has no terminal. Leave a readable diagnostic if startup fails.
        log_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Glox" / "Aion2Checklist"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "startup.log"
        log_file.write_text(traceback.format_exc(), encoding="utf-8")
        if sys.stderr:
            traceback.print_exc()
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, f"Não foi possível abrir o A2Checklist. / Could not open A2Checklist.\n\n{log_file}",
                "A2Checklist", 0x10,
            )
        raise SystemExit(1)
