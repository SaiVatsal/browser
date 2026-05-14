"""
april/settings_dialog.py — Settings dialog for April browser customization.
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QTabWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QCheckBox, QSpinBox, QPushButton,
    QGroupBox, QFormLayout, QColorDialog, QLineEdit
)


class ColorButton(QPushButton):
    """Button that shows and picks a color."""
    color_changed = pyqtSignal(str, str)  # key, hex_color

    def __init__(self, key: str, color: str, parent=None):
        super().__init__(parent)
        self.key = key
        self._color = color
        self._update_style()
        self.clicked.connect(self._pick)

    def _update_style(self):
        self.setFixedSize(40, 28)
        self.setStyleSheet(
            f"background-color: {self._color}; border: 2px solid #555; border-radius: 4px;"
        )

    def _pick(self):
        from PyQt6.QtGui import QColor
        c = QColorDialog.getColor(QColor(self._color), self, f"Pick {self.key}")
        if c.isValid():
            self._color = c.name()
            self._update_style()
            self.color_changed.emit(self.key, self._color)


class SettingsDialog(QDialog):
    """Tabbed settings dialog: Appearance | Privacy | Security | Search | About."""

    settings_changed = pyqtSignal(dict)

    def __init__(self, theme_engine=None, store=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("April Settings")
        self.setMinimumSize(560, 480)
        self._theme = theme_engine
        self._store = store
        self._changes: dict = {}

        layout = QVBoxLayout(self)
        tabs = QTabWidget()

        tabs.addTab(self._create_appearance_tab(), "🎨 Appearance")
        tabs.addTab(self._create_privacy_tab(), "🔒 Privacy")
        tabs.addTab(self._create_security_tab(), "🛡️ Security")
        tabs.addTab(self._create_search_tab(), "🔍 Search")
        tabs.addTab(self._create_about_tab(), "ℹ️ About")

        layout.addWidget(tabs)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _create_appearance_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)

        # Theme selector
        theme_group = QGroupBox("Theme")
        tl = QFormLayout(theme_group)
        self.theme_combo = QComboBox()
        themes = self._theme.available_themes() if self._theme else ["Midnight", "Daylight"]
        self.theme_combo.addItems(themes)
        tl.addRow("Theme:", self.theme_combo)

        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(10, 24)
        self.font_size_spin.setValue(13)
        tl.addRow("Font Size:", self.font_size_spin)

        layout.addWidget(theme_group)

        # Sound settings
        sound_group = QGroupBox("Sounds")
        sl = QVBoxLayout(sound_group)
        self.sounds_check = QCheckBox("Enable UI sounds")
        self.sounds_check.setChecked(True)
        sl.addWidget(self.sounds_check)
        layout.addWidget(sound_group)

        # Color overrides
        color_group = QGroupBox("Custom Colors")
        cl = QFormLayout(color_group)
        self._color_btns = {}
        for key, default in [("primary", "#58a6ff"), ("accent", "#f78166"), ("background", "#0d1117")]:
            cur = self._theme.get_color(key, default) if self._theme else default
            btn = ColorButton(key, cur)
            btn.color_changed.connect(self._on_color_change)
            cl.addRow(f"{key.title()}:", btn)
            self._color_btns[key] = btn
        layout.addWidget(color_group)

        layout.addStretch()
        return w

    def _create_privacy_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        g = QGroupBox("Content Filtering")
        gl = QVBoxLayout(g)
        self.adblock_check = QCheckBox("Enable ad blocker")
        self.adblock_check.setChecked(True)
        gl.addWidget(self.adblock_check)
        self.dns_check = QCheckBox("Enable adult content filter")
        self.dns_check.setChecked(True)
        gl.addWidget(self.dns_check)
        layout.addWidget(g)
        h = QGroupBox("HTTPS")
        hl = QVBoxLayout(h)
        self.https_check = QCheckBox("Force HTTPS on all requests")
        self.https_check.setChecked(True)
        hl.addWidget(self.https_check)
        layout.addWidget(h)
        layout.addStretch()
        return w

    def _create_security_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        g = QGroupBox("Security Measures")
        gl = QVBoxLayout(g)
        for text in [
            "✅ DevTools access blocked (F12, Ctrl+Shift+I)",
            "✅ Context menu inspect disabled",
            "✅ Chromium sandbox enabled",
            "✅ Invalid certificates rejected",
            "✅ Remote debugging disabled",
            "✅ All data encrypted at rest",
        ]:
            gl.addWidget(QLabel(text))
        layout.addWidget(g)
        layout.addStretch()
        return w

    def _create_search_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        g = QGroupBox("Search Engine")
        gl = QFormLayout(g)
        self.search_combo = QComboBox()
        self.search_combo.addItems(["DuckDuckGo", "Google", "Bing"])
        gl.addRow("Default engine:", self.search_combo)
        layout.addWidget(g)
        h = QGroupBox("Home Page")
        hl = QFormLayout(h)
        self.home_input = QLineEdit("https://duckduckgo.com")
        hl.addRow("Home URL:", self.home_input)
        layout.addWidget(h)
        layout.addStretch()
        return w

    def _create_about_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("April Browser")
        title.setStyleSheet("font-size: 24px; font-weight: bold;")
        layout.addWidget(title, alignment=Qt.AlignmentFlag.AlignCenter)
        ver = QLabel("Version 1.0.0")
        ver.setStyleSheet("font-size: 14px; color: #8b949e;")
        layout.addWidget(ver, alignment=Qt.AlignmentFlag.AlignCenter)
        desc = QLabel("A secure, fast, and customizable Python-based browser.")
        desc.setStyleSheet("color: #8b949e; margin-top: 8px;")
        desc.setWordWrap(True)
        layout.addWidget(desc, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        return w

    def _on_color_change(self, key, color):
        self._changes[f"color_{key}"] = color

    def _save(self):
        self._changes["theme"] = self.theme_combo.currentText()
        self._changes["font_size"] = self.font_size_spin.value()
        self._changes["sounds_enabled"] = self.sounds_check.isChecked()
        self._changes["adblock_enabled"] = self.adblock_check.isChecked()
        self._changes["dns_filter_enabled"] = self.dns_check.isChecked()
        self._changes["https_enforced"] = self.https_check.isChecked()
        self._changes["search_engine"] = self.search_combo.currentText()
        self._changes["home_url"] = self.home_input.text()
        self.settings_changed.emit(self._changes)
        if self._store:
            self._store.save("settings", self._changes)
        self.accept()
