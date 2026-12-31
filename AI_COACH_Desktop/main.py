from pathlib import Path
import sys


if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    local_packages = Path(__file__).resolve().parent / ".deps"
    if local_packages.is_dir():
        sys.path.append(str(local_packages))


def main():
    sys.dont_write_bytecode = True
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        from AI_COACH_Desktop.workers.process_entry import main as worker
        return worker(sys.argv[2])
    try:
        from AI_COACH_Desktop.ui.main_window import launch
    except ModuleNotFoundError as exc:
        print(f"Thiếu dependency ứng dụng ({exc.name}). Chạy setup_env.bat rồi mở lại.", file=sys.stderr)
        return 1
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())

