"""
april/url_bar.py — Smart URL / search bar for April browser.
"""
import re
from PyQt6.QtCore import Qt, pyqtSignal, QUrl, QSize
from PyQt6.QtGui import QIcon, QKeyEvent
from PyQt6.QtWidgets import (
    QLineEdit, QHBoxLayout, QWidget, QToolButton,
    QCompleter, QProgressBar, QLabel
)

URL_PATTERN = re.compile(
    r'^(https?://)?'
    r'([a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}'
    r'(/.*)?$'
)

SEARCH_ENGINES = {
    "DuckDuckGo": "https://duckduckgo.com/?q={}",
    "Google": "https://www.google.com/search?q={}",
    "Bing": "https://www.bing.com/search?q={}",
}


class UrlBar(QWidget):
    """Combined URL bar + search bar with security indicators."""

    url_submitted = pyqtSignal(QUrl)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._search_engine = "DuckDuckGo"
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Security indicator
        self.security_icon = QLabel("🔒")
        self.security_icon.setFixedWidth(24)
        self.security_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.security_icon.setToolTip("Secure connection")
        layout.addWidget(self.security_icon)

        # URL input
        self.input = QLineEdit()
        self.input.setPlaceholderText("Search or enter URL...")
        self.input.setObjectName("urlBarInput")
        self.input.returnPressed.connect(self._on_submit)
        self.input.setClearButtonEnabled(True)
        layout.addWidget(self.input, 1)

        # Shield / ad-block badge
        self.shield_btn = QToolButton()
        self.shield_btn.setText("🛡️ 0")
        self.shield_btn.setObjectName("shieldButton")
        self.shield_btn.setToolTip("Ads blocked on this page")
        self.shield_btn.setFixedHeight(30)
        layout.addWidget(self.shield_btn)

        # Progress bar (thin, at bottom of url bar)
        self.progress = QProgressBar()
        self.progress.setMaximumHeight(3)
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        self.progress.setObjectName("urlProgress")

    def _on_submit(self):
        text = self.input.text().strip()
        if not text:
            return
        if URL_PATTERN.match(text):
            if not text.startswith(("http://", "https://")):
                text = "https://" + text
            self.url_submitted.emit(QUrl(text))
        else:
            template = SEARCH_ENGINES.get(self._search_engine, SEARCH_ENGINES["DuckDuckGo"])
            search_url = template.format(text.replace(" ", "+"))
            self.url_submitted.emit(QUrl(search_url))

    def set_url(self, url: QUrl):
        self.input.setText(url.toString())
        scheme = url.scheme()
        if scheme == "https":
            self.security_icon.setText("🔒")
            self.security_icon.setToolTip("Secure connection (HTTPS)")
        elif scheme == "http":
            self.security_icon.setText("⚠️")
            self.security_icon.setToolTip("Insecure connection (HTTP)")
        else:
            self.security_icon.setText("ℹ️")
            self.security_icon.setToolTip(f"Scheme: {scheme}")

    def set_progress(self, value: int):
        if value <= 0 or value >= 100:
            self.progress.setVisible(False)
            self.progress.setValue(0)
        else:
            self.progress.setVisible(True)
            self.progress.setValue(value)

    def update_shield(self, count: int):
        self.shield_btn.setText(f"🛡️ {count}")

    def set_search_engine(self, name: str):
        if name in SEARCH_ENGINES:
            self._search_engine = name

    def focus_input(self):
        self.input.setFocus()
        self.input.selectAll()
