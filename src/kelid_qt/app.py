"""Application entry point for the Qt desktop interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    from kelid import __version__

    parser = argparse.ArgumentParser(
        prog="kelid-qt",
        description="اَبینوت کلید — نسخهٔ میزکار Qt",
    )
    parser.add_argument("--data-dir", type=Path, default=None, help="مسیر داده‌ها (پیش‌فرض ~/.kelid)")
    parser.add_argument("--idle-minutes", type=int, default=15, help="زمان قفل خودکار بی‌کاری، بین ۱ تا ۲۴۰ دقیقه")
    parser.add_argument("--lang", choices=("fa", "en"), default=None, help="زبان رابط")
    parser.add_argument("--version", action="version", version=f"kelid-qt {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not 1 <= args.idle_minutes <= 240:
        parser.error("زمان قفل خودکار باید بین ۱ تا ۲۴۰ دقیقه باشد.")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("PySide6 نصب نیست. برای نسخهٔ Qt دستور `pip install -e \".[qt]\"` را اجرا کنید.", file=sys.stderr)
        return 2
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Abinot Kelid")
    app.setApplicationDisplayName("Abinot Kelid")
    app.setOrganizationName("Abinot")
    from kelid import __version__

    app.setApplicationVersion(__version__)
    from .main_window import MainWindow

    window = MainWindow(data_dir=args.data_dir, idle_minutes=args.idle_minutes, language=args.lang)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
