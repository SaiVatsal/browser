"""
april/theme_engine.py — Dynamic theming and sound manager for April browser.

Converts JSON theme configs to QSS stylesheets at runtime and manages
UI sound effects for tab open/close/click actions.
"""

import json
import os
from pathlib import Path
from typing import Optional, Any

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication

try:
    from PyQt6.QtMultimedia import QSoundEffect
    HAS_SOUND = True
except ImportError:
    HAS_SOUND = False


class ThemeEngine:
    """Manages themes and generates QSS stylesheets dynamically."""

    def __init__(self, themes_dir: Optional[str] = None):
        if themes_dir:
            self.themes_dir = Path(themes_dir)
        else:
            self.themes_dir = Path(__file__).parent / "resources" / "themes"

        self._current_theme: dict = {}
        self._custom_overrides: dict = {}
        self._sounds: dict[str, Optional[QSoundEffect]] = {}

    # ── Theme Loading ─────────────────────────────────────────────────

    def available_themes(self) -> list[str]:
        """List available theme names."""
        themes = []
        if self.themes_dir.exists():
            for f in self.themes_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    themes.append(data.get("name", f.stem))
                except Exception:
                    themes.append(f.stem)
        return themes

    def load_theme(self, name: str) -> dict:
        """Load a theme by name."""
        for f in self.themes_dir.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if data.get("name", "").lower() == name.lower() or f.stem.lower() == name.lower():
                    self._current_theme = data
                    self._load_sounds(data.get("sounds", {}))
                    return data
            except Exception:
                continue
        return {}

    def get_current_theme(self) -> dict:
        """Return the current theme dict."""
        return self._current_theme

    def set_custom_overrides(self, overrides: dict):
        """Apply user-custom color overrides on top of the current theme."""
        self._custom_overrides = overrides

    def get_color(self, key: str, fallback: str = "#888888") -> str:
        """Get a color value, checking overrides first."""
        if key in self._custom_overrides:
            return self._custom_overrides[key]
        return self._current_theme.get("colors", {}).get(key, fallback)

    # ── QSS Generation ────────────────────────────────────────────────

    def generate_qss(self) -> str:
        """Generate a complete QSS stylesheet from the current theme."""
        c = lambda key, fb="#888": self.get_color(key, fb)
        t = self._current_theme
        font = t.get("font", {})
        family = font.get("family", "Segoe UI, sans-serif")
        size = font.get("size", 13)
        radius = t.get("borderRadius", 8)

        return f"""
/* ═══════════════════════════════════════════════════════════════
   April Browser — Auto-generated QSS
   Theme: {t.get('name', 'Custom')}
   ═══════════════════════════════════════════════════════════════ */

/* ── Global ─────────────────────────────────────────────────── */
* {{
    font-family: {family};
    font-size: {size}px;
}}

QMainWindow {{
    background-color: {c('background')};
    color: {c('text')};
}}

QWidget {{
    background-color: transparent;
    color: {c('text')};
}}

/* QWebEngineView must NOT inherit transparent background —
   it breaks Chromium's GPU compositor and causes blank pages */
QWebEngineView {{
    background-color: {c('background')};
}}

/* ── Menu Bar ───────────────────────────────────────────────── */
QMenuBar {{
    background-color: {c('surface')};
    color: {c('text')};
    border-bottom: 1px solid {c('border')};
    padding: 2px 4px;
}}

QMenuBar::item {{
    padding: 6px 12px;
    border-radius: {radius // 2}px;
}}

QMenuBar::item:selected {{
    background-color: {c('surfaceHover')};
}}

QMenu {{
    background-color: {c('surface')};
    color: {c('text')};
    border: 1px solid {c('border')};
    border-radius: {radius}px;
    padding: 4px;
}}

QMenu::item {{
    padding: 8px 32px 8px 16px;
    border-radius: {radius // 2}px;
}}

QMenu::item:selected {{
    background-color: {c('primary')};
    color: #ffffff;
}}

QMenu::separator {{
    height: 1px;
    background-color: {c('border')};
    margin: 4px 8px;
}}

/* ── Tab Bar ────────────────────────────────────────────────── */
QTabWidget::pane {{
    border: none;
    background-color: {c('background')};
}}

QTabBar {{
    background-color: {c('tabBar')};
    border: none;
    qproperty-drawBase: 0;
}}

QTabBar::tab {{
    background-color: {c('tabBar')};
    color: {c('textSecondary')};
    padding: 8px 16px;
    margin: 0px 1px;
    border: none;
    border-bottom: 2px solid transparent;
    min-width: 100px;
    max-width: 240px;
}}

QTabBar::tab:hover {{
    background-color: {c('tabHover')};
    color: {c('text')};
}}

QTabBar::tab:selected {{
    background-color: {c('surfaceHover')};
    color: {c('text')};
    border-bottom: 2px solid {c('tabActive')};
}}

QTabBar::close-button {{
    image: none;
    subcontrol-position: right;
    padding: 2px;
    border-radius: 4px;
}}

QTabBar::close-button:hover {{
    background-color: {c('danger')};
}}

/* ── Toolbar (URL bar, favorites) ───────────────────────────── */
QToolBar {{
    background-color: {c('surface')};
    border: none;
    border-bottom: 1px solid {c('border')};
    padding: 4px 8px;
    spacing: 6px;
}}

QToolBar::separator {{
    width: 1px;
    background-color: {c('border')};
    margin: 4px 4px;
}}

/* ── Buttons ────────────────────────────────────────────────── */
QPushButton, QToolButton {{
    background-color: transparent;
    color: {c('textSecondary')};
    border: none;
    padding: 6px 10px;
    border-radius: {radius // 2}px;
}}

QPushButton:hover, QToolButton:hover {{
    background-color: {c('surfaceHover')};
    color: {c('text')};
}}

QPushButton:pressed, QToolButton:pressed {{
    background-color: {c('borderLight')};
}}

QPushButton:checked, QToolButton:checked {{
    background-color: {c('primary')};
    color: #ffffff;
}}

/* ── URL Bar (QLineEdit) ────────────────────────────────────── */
QLineEdit {{
    background-color: {c('urlBar')};
    color: {c('text')};
    border: 1px solid {c('border')};
    border-radius: {radius}px;
    padding: 8px 12px;
    selection-background-color: {c('primary')};
    selection-color: #ffffff;
}}

QLineEdit:focus {{
    background-color: {c('urlBarFocus')};
    border: 1px solid {c('primary')};
}}

/* ── Scrollbars ─────────────────────────────────────────────── */
QScrollBar:vertical {{
    background-color: transparent;
    width: 10px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background-color: {c('scrollbar')};
    border-radius: 5px;
    min-height: 40px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {c('scrollbarHover')};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QScrollBar:horizontal {{
    background-color: transparent;
    height: 10px;
    margin: 0;
}}

QScrollBar::handle:horizontal {{
    background-color: {c('scrollbar')};
    border-radius: 5px;
    min-width: 40px;
}}

QScrollBar::handle:horizontal:hover {{
    background-color: {c('scrollbarHover')};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

/* ── Status Bar ─────────────────────────────────────────────── */
QStatusBar {{
    background-color: {c('surface')};
    color: {c('textSecondary')};
    border-top: 1px solid {c('border')};
    font-size: {size - 1}px;
}}

/* ── Tooltips ───────────────────────────────────────────────── */
QToolTip {{
    background-color: {c('surface')};
    color: {c('text')};
    border: 1px solid {c('border')};
    border-radius: {radius // 2}px;
    padding: 6px 10px;
}}

/* ── Dialog & Settings ──────────────────────────────────────── */
QDialog {{
    background-color: {c('background')};
    color: {c('text')};
}}

QTabWidget QTabBar::tab {{
    min-width: 120px;
}}

QGroupBox {{
    border: 1px solid {c('border')};
    border-radius: {radius}px;
    margin-top: 16px;
    padding-top: 20px;
    font-weight: bold;
    color: {c('text')};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}}

QCheckBox {{
    spacing: 8px;
    color: {c('text')};
}}

QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: 2px solid {c('border')};
    border-radius: 4px;
    background-color: {c('surface')};
}}

QCheckBox::indicator:checked {{
    background-color: {c('primary')};
    border-color: {c('primary')};
}}

QComboBox {{
    background-color: {c('urlBar')};
    color: {c('text')};
    border: 1px solid {c('border')};
    border-radius: {radius // 2}px;
    padding: 6px 12px;
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {c('surface')};
    color: {c('text')};
    border: 1px solid {c('border')};
    selection-background-color: {c('primary')};
    selection-color: #ffffff;
}}

QSpinBox {{
    background-color: {c('urlBar')};
    color: {c('text')};
    border: 1px solid {c('border')};
    border-radius: {radius // 2}px;
    padding: 6px 8px;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background-color: {c('border')};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background-color: {c('primary')};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}}

QProgressBar {{
    background-color: {c('surface')};
    border: none;
    border-radius: 2px;
    height: 3px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {c('primary')};
    border-radius: 2px;
}}
"""

    def apply(self, app: QApplication):
        """Apply the current theme to the application."""
        qss = self.generate_qss()
        app.setStyleSheet(qss)

    # ── Sound Manager ─────────────────────────────────────────────────

    def _load_sounds(self, sound_config: dict):
        """Load sound effects from theme config."""
        if not HAS_SOUND or not sound_config.get("enabled", False):
            self._sounds = {}
            return

        sounds_dir = Path(__file__).parent / "resources" / "sounds"

        for key in ("tabOpen", "tabClose", "click"):
            rel_path = sound_config.get(key, "")
            if rel_path:
                full_path = Path(__file__).parent / "resources" / rel_path
                if full_path.exists():
                    effect = QSoundEffect()
                    effect.setSource(QUrl.fromLocalFile(str(full_path)))
                    effect.setVolume(0.5)
                    self._sounds[key] = effect
                else:
                    self._sounds[key] = None
            else:
                self._sounds[key] = None

    def play_sound(self, name: str):
        """Play a named sound effect (tabOpen, tabClose, click)."""
        sound = self._sounds.get(name)
        if sound and HAS_SOUND:
            try:
                sound.play()
            except Exception:
                pass

    @property
    def sounds_enabled(self) -> bool:
        return bool(self._sounds)
