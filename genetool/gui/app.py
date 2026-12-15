"""GeneTool GUI Application entry point."""

from __future__ import annotations
import logging
import sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from genetool.gui.main_window import MainWindow
from genetool.storage.logging_config import setup_logging

logger = logging.getLogger(__name__)


def _redact_message_boxes() -> None:
    """Scrub credentials from every message box the app shows.

    Error dialogs display ``str(exception)``, and network exceptions can carry
    the request URL with the NCBI API key and e-mail in it. Filtering here
    covers every dialog, including ones added later.
    """
    from PySide6.QtWidgets import QMessageBox
    from genetool.providers.redact import redact_secrets

    for name in ("critical", "warning", "information", "question"):
        original = getattr(QMessageBox, name)

        def wrapper(parent, title, text, *args, _original=original, **kwargs):
            return _original(parent, title, redact_secrets(text), *args, **kwargs)

        setattr(QMessageBox, name, staticmethod(wrapper))


def _run_selftest() -> int:
    """Runs the built-in self-test and writes the result where it can be read.

    The shipped executable is windowed, so it has no console to print to. This
    writes the report beside the executable's log directory and also to a path
    given after the flag, which lets an installed copy be verified without a
    developer environment.
    """
    import io as _io
    import contextlib

    from genetool.cli.main import run_selftest

    buffer = _io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        try:
            code = run_selftest()
        except Exception as exc:          # a crash is itself a failed self-test
            buffer.write(f"\nSELFTEST CRASHED: {type(exc).__name__}: {exc}\n")
            code = 2
    report = buffer.getvalue()

    targets = []
    args = sys.argv[sys.argv.index("--selftest") + 1:]
    if args and not args[0].startswith("-"):
        targets.append(Path(args[0]))
    from genetool.storage.paths import get_appdata_dir
    targets.append(get_appdata_dir() / "logs" / "selftest.txt")
    for target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(report, encoding="utf-8")
        except OSError:
            pass
    return code


def main() -> int:
    setup_logging()

    if "--selftest" in sys.argv:
        return _run_selftest()

    if "--run-script" in sys.argv:
        # Runs a developer probe inside the frozen interpreter, so the packaged
        # app's own import environment can be exercised. Gated so it does
        # nothing unless a path is passed; the shipped app never triggers it.
        idx = sys.argv.index("--run-script")
        script = Path(sys.argv[idx + 1])
        rest = sys.argv[idx + 2:]
        sys.argv = [str(script), *rest]
        code = compile(script.read_text(encoding="utf-8"), str(script), "exec")
        exec(code, {"__name__": "__main__", "__file__": str(script)})
        return 0

    app = QApplication(sys.argv)
    _redact_message_boxes()
    app.setApplicationName("GeneTool Workstation")
    app.setOrganizationName("GeneTool")

    # Set light botanical palette by default to override OS dark-mode injection
    from genetool.gui.theme import create_light_palette
    app.setPalette(create_light_palette())

    icon_path = Path(__file__).parent / "assets" / "icon.ico"
    if not icon_path.exists():
        icon_path = Path(__file__).parent / "assets" / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.show()
    # After the window is on screen: offer the learning examples once per install.
    from PySide6.QtCore import QTimer
    QTimer.singleShot(900, window.offer_examples_on_first_run)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
