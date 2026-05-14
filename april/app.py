"""
april/app.py — Application bootstrap for April browser.
"""
import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from april.security import apply_chromium_security_flags
from april.theme_engine import ThemeEngine
from april.encrypted_store import EncryptedStore
from april.browser_window import BrowserWindow


class AprilApp:
    """Bootstrap the April browser application."""

    def __init__(self, argv=None):
        # Apply security flags BEFORE QApplication
        apply_chromium_security_flags()

        self._argv = argv or sys.argv
        self._app = QApplication(self._argv)
        self._app.setApplicationName("April")
        self._app.setOrganizationName("AprilBrowser")
        self._app.setApplicationVersion("1.0.0")

        # High-DPI support
        self._app.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

        # Initialize encrypted store
        self._store = EncryptedStore()

        # Initialize theme engine
        self._theme = ThemeEngine()
        saved = self._store.load("settings", {})
        theme_name = saved.get("theme", "Midnight") if saved else "Midnight"
        self._theme.load_theme(theme_name)
        self._theme.apply(self._app)

        # Create browser window
        self._window = BrowserWindow(self._theme, self._store)

    def run(self) -> int:
        """Run the application event loop."""
        self._window.show()
        return self._app.exec()
