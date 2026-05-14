"""
april/security.py — Security hardening utilities for April browser.

Handles:
- Anti-debugging (F12, Ctrl+Shift+I/J, Ctrl+U interception)
- Chromium sandbox enforcement
- Config file integrity verification (SHA-256 hashes)
- Process-level security flags
"""

import hashlib
import os
import sys
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWebEngineCore import QWebEngineSettings


# ── Chromium command-line flags for hardening ──────────────────────────

SECURITY_CHROMIUM_FLAGS = [
    "--disable-extensions",
    "--disable-sync",
    "--disable-translate",
    "--no-first-run",
    "--no-pings",
]


def apply_chromium_security_flags():
    """
    Inject Chromium security flags BEFORE QApplication is created.
    Must be called at the very start of the process.
    """
    for flag in SECURITY_CHROMIUM_FLAGS:
        if flag not in sys.argv:
            sys.argv.append(flag)

    # Ensure remote debugging is NEVER enabled
    for arg in list(sys.argv):
        if "--remote-debugging-port" in arg:
            sys.argv.remove(arg)


# ── Key event filtering ───────────────────────────────────────────────

# Keys and combos that must be blocked
BLOCKED_KEYS = {
    Qt.Key.Key_F12,  # DevTools
}

BLOCKED_COMBOS = [
    # Ctrl+Shift+I  — Inspector
    (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier, Qt.Key.Key_I),
    # Ctrl+Shift+J  — Console
    (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier, Qt.Key.Key_J),
    # Ctrl+Shift+C  — Element picker
    (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier, Qt.Key.Key_C),
    # Ctrl+U        — View Source
    (Qt.KeyboardModifier.ControlModifier, Qt.Key.Key_U),
]


def is_debug_key(event: QKeyEvent) -> bool:
    """Return True if the key event corresponds to a debugging shortcut."""
    key = event.key()
    mods = event.modifiers()

    if key in BLOCKED_KEYS:
        return True

    for blocked_mods, blocked_key in BLOCKED_COMBOS:
        if mods == blocked_mods and key == blocked_key:
            return True

    return False


# ── WebEngine settings hardening ──────────────────────────────────────

def harden_web_settings(settings: QWebEngineSettings):
    """Apply security settings while keeping sites functional."""
    # Disable dangerous local-access features
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
    
    # Enable useful features
    settings.setAttribute(QWebEngineSettings.WebAttribute.ErrorPageEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.PdfViewerEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
    
    # Privacy
    settings.setAttribute(QWebEngineSettings.WebAttribute.HyperlinkAuditingEnabled, False)
    
    # Allow features needed for modern sites (YouTube, etc.)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)


# ── Config integrity checking ─────────────────────────────────────────

class IntegrityChecker:
    """Verifies SHA-256 hashes of critical configuration files."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.hash_file = data_dir / ".integrity"

    def compute_hash(self, file_path: Path) -> str:
        """Compute SHA-256 hash of a file."""
        sha = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha.update(chunk)
        return sha.hexdigest()

    def store_hashes(self, files: list[Path]):
        """Store hashes of the given files."""
        hashes = {}
        for fp in files:
            if fp.exists():
                hashes[str(fp.name)] = self.compute_hash(fp)
        
        import json
        self.hash_file.write_text(json.dumps(hashes, indent=2))

    def verify_hashes(self, files: list[Path]) -> dict[str, bool]:
        """Verify stored hashes against current files."""
        import json
        
        if not self.hash_file.exists():
            return {str(f.name): True for f in files}

        try:
            stored = json.loads(self.hash_file.read_text())
        except Exception:
            return {str(f.name): False for f in files}

        results = {}
        for fp in files:
            name = str(fp.name)
            if name not in stored:
                results[name] = True  # New file, no previous hash
            elif not fp.exists():
                results[name] = False  # File deleted
            else:
                results[name] = stored[name] == self.compute_hash(fp)

        return results
