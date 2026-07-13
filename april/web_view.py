"""
april/web_view.py — Hardened QWebEngineView subclass for April browser.

Handles:
- Debug key interception (F12, Ctrl+Shift+I, etc.)
- Custom right-click context menu (no Inspect option)
- Tab lifecycle integration (suspend / resume)
- Sandbox settings enforcement
"""

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QKeyEvent
from PyQt6.QtWidgets import QMenu
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineSettings, QWebEnginePage

from april.security import is_debug_key, harden_web_settings
from april.web_page import AprilWebPage


class AprilWebView(QWebEngineView):
    """
    Security-hardened web view for the April browser.
    
    Blocks all developer tool access, provides a safe context menu,
    and integrates with the tab lifecycle system.
    """

    # Emitted when the user requests a new tab from this view
    new_tab_requested = pyqtSignal(QUrl)

    def __init__(self, profile=None, dns_filter=None, parent=None):
        super().__init__(parent)

        # Create and attach hardened page
        self._page = AprilWebPage(profile, self)
        self._page.set_dns_filter(dns_filter)
        self._page.new_tab_requested.connect(self.new_tab_requested)
        self.setPage(self._page)

        # Apply security settings
        harden_web_settings(self.settings())

        # Ensure opaque background — prevents blank rendering when
        # parent QWidget has transparent background via QSS
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        # Track state
        self._is_suspended = False
        self._suspended_url: str = ""
        self._suspended_title: str = ""
        self._suspended_scroll_pos: int = 0

    # ── Debug Key Blocking ────────────────────────────────────────────

    def keyPressEvent(self, event: QKeyEvent):
        """Block all debugging keyboard shortcuts."""
        if is_debug_key(event):
            event.accept()
            return  # Swallow the event
        super().keyPressEvent(event)

    # ── Context Menu (No Inspect) ─────────────────────────────────────

    def contextMenuEvent(self, event):
        """Provide a safe context menu without Inspect/DevTools options."""
        menu = QMenu(self)
        menu.setObjectName("aprilContextMenu")

        page = self.page()

        # Back / Forward
        back_action = menu.addAction("← Back")
        back_action.setEnabled(page.history().canGoBack())
        back_action.triggered.connect(self.back)

        forward_action = menu.addAction("→ Forward")
        forward_action.setEnabled(page.history().canGoForward())
        forward_action.triggered.connect(self.forward)

        menu.addSeparator()

        # Reload
        reload_action = menu.addAction("⟳ Reload")
        reload_action.triggered.connect(self.reload)

        menu.addSeparator()

        # Copy / Select All
        copy_action = menu.addAction("Copy")
        copy_action.setShortcut("Ctrl+C")
        copy_action.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.Copy))

        select_all_action = menu.addAction("Select All")
        select_all_action.setShortcut("Ctrl+A")
        select_all_action.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.SelectAll))

        menu.addSeparator()

        # Save page
        save_action = menu.addAction("Save Page As...")
        save_action.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.SavePage))

        menu.exec(event.globalPos())

    # ── Tab Lifecycle ─────────────────────────────────────────────────

    def suspend(self) -> dict:
        """
        Suspend this view to free memory.
        Returns state dict for later restoration.
        """
        state = {
            "url": self.url().toString(),
            "title": self.title() or "Untitled",
            "icon": None,  # Favicon would be serialized separately
        }
        
        # Get scroll position before suspending
        self.page().runJavaScript(
            "window.scrollY",
            lambda val: state.update({"scroll_y": val or 0})
        )

        self._suspended_url = state["url"]
        self._suspended_title = state["title"]
        self._is_suspended = True

        # Discard the page content to free memory
        self.setHtml("")
        
        return state

    def resume(self, state: dict):
        """Resume from a suspended state."""
        url = state.get("url", "")
        if url:
            self.load(QUrl(url))
        
        scroll_y = state.get("scroll_y", 0)
        if scroll_y:
            self.loadFinished.connect(
                lambda ok, sy=scroll_y: self._restore_scroll(sy)
            )
        
        self._is_suspended = False

    def _restore_scroll(self, scroll_y: int):
        """Restore scroll position after page load."""
        self.page().runJavaScript(f"window.scrollTo(0, {scroll_y});")
        # Disconnect to avoid repeated calls
        try:
            self.loadFinished.disconnect()
        except Exception:
            pass

    @property
    def is_suspended(self) -> bool:
        return self._is_suspended
