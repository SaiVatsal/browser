"""
april/tab_manager.py — Tab lifecycle manager for hundreds of tabs.

3-tier lifecycle: Active → Frozen → Suspended
Only ~5 web views exist at once; all others are metadata-only.
"""
import time
from dataclasses import dataclass, field
from typing import Optional

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QTabWidget, QTabBar, QMenu, QWidget, QVBoxLayout

from april.web_view import AprilWebView


@dataclass
class TabState:
    """Lightweight metadata for a suspended tab."""
    url: str = ""
    title: str = "New Tab"
    icon_text: str = "🌐"
    scroll_y: int = 0
    last_active: float = 0.0
    is_pinned: bool = False


class ScrollableTabBar(QTabBar):
    """Tab bar that supports scrolling for many tabs."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setExpanding(False)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.setDocumentMode(True)
        self.setUsesScrollButtons(True)
        self.setMovable(True)
        self.setTabsClosable(True)


class TabManager(QTabWidget):
    """Manages hundreds of tabs with efficient suspension."""

    tab_count_changed = pyqtSignal(int)

    MAX_ACTIVE_VIEWS = 5
    FREEZE_AFTER_SEC = 120    # 2 minutes
    SUSPEND_AFTER_SEC = 300   # 5 minutes
    SWEEP_INTERVAL_MS = 30000 # 30 seconds

    def __init__(self, profile=None, dns_filter=None, theme_engine=None, parent=None):
        super().__init__(parent)
        self._profile = profile
        self._dns_filter = dns_filter
        self._theme = theme_engine

        # State tracking
        self._tab_states: dict[int, TabState] = {}  # tab index -> state
        self._active_views: dict[int, AprilWebView] = {}  # tab index -> view
        self._tab_id_counter = 0

        # Custom tab bar
        tab_bar = ScrollableTabBar(self)
        self.setTabBar(tab_bar)
        tab_bar.tabCloseRequested.connect(self.close_tab)
        tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(self._tab_context_menu)

        # Connect tab change
        self.currentChanged.connect(self._on_tab_changed)

        # Lifecycle sweep timer
        self._sweep_timer = QTimer(self)
        self._sweep_timer.timeout.connect(self._sweep_tabs)
        self._sweep_timer.start(self.SWEEP_INTERVAL_MS)

    # ── Tab Creation ──────────────────────────────────────────────────

    def add_tab(self, url: str = "", title: str = "New Tab") -> int:
        """Create a new tab. Returns the tab index."""
        state = TabState(
            url=url or "about:blank",
            title=title,
            last_active=time.time(),
        )

        # Create placeholder widget
        placeholder = QWidget()
        placeholder.setObjectName(f"tab_placeholder_{self._tab_id_counter}")
        layout = QVBoxLayout(placeholder)
        layout.setContentsMargins(0, 0, 0, 0)

        # Pre-register the state at the expected index BEFORE addTab(),
        # because addTab() triggers currentChanged → _ensure_view() which
        # needs the state to already exist.
        expected_idx = self.count()
        self._tab_states[expected_idx] = state

        idx = self.addTab(placeholder, f"🌐 {title}")
        self._tab_id_counter += 1

        # If a URL was provided, activate it
        if url:
            self.setCurrentIndex(idx)

        self.tab_count_changed.emit(self.count())

        if self._theme:
            self._theme.play_sound("tabOpen")

        return idx

    def _ensure_view(self, index: int) -> Optional[AprilWebView]:
        """Ensure a real web view exists for the given tab index."""
        if index in self._active_views:
            return self._active_views[index]

        state = self._tab_states.get(index)
        if state is None:
            return None

        # Enforce max active views by suspending oldest
        while len(self._active_views) >= self.MAX_ACTIVE_VIEWS:
            self._suspend_oldest()

        # Create view
        view = AprilWebView(
            profile=self._profile,
            dns_filter=self._dns_filter,
            parent=self.widget(index)
        )

        # Connect signals
        view.titleChanged.connect(lambda t, i=index: self._on_title_changed(i, t))
        view.urlChanged.connect(lambda u, i=index: self._on_url_changed(i, u))
        view.new_tab_requested.connect(lambda u: self.add_tab(u.toString()))

        # Add to the placeholder layout
        widget = self.widget(index)
        if widget:
            layout = widget.layout()
            if layout:
                layout.addWidget(view)

        self._active_views[index] = view

        # Load URL
        if state.url and state.url != "about:blank":
            view.load(QUrl(state.url))

        state.last_active = time.time()
        return view

    # ── Tab Switching ─────────────────────────────────────────────────

    def _on_tab_changed(self, index: int):
        if index < 0:
            return
        self._ensure_view(index)
        state = self._tab_states.get(index)
        if state:
            state.last_active = time.time()

    def _on_title_changed(self, index: int, title: str):
        if index < self.count():
            display = title[:30] + "..." if len(title) > 30 else title
            self.setTabText(index, f"🌐 {display}")
            state = self._tab_states.get(index)
            if state:
                state.title = title

    def _on_url_changed(self, index: int, url: QUrl):
        state = self._tab_states.get(index)
        if state:
            state.url = url.toString()

    # ── Tab Lifecycle ─────────────────────────────────────────────────

    def _suspend_oldest(self):
        """Suspend the least-recently-used active view."""
        current = self.currentIndex()
        oldest_idx = None
        oldest_time = float("inf")

        for idx, view in self._active_views.items():
            if idx == current:
                continue
            state = self._tab_states.get(idx)
            if state and state.last_active < oldest_time:
                oldest_time = state.last_active
                oldest_idx = idx

        if oldest_idx is not None:
            self._suspend_tab(oldest_idx)

    def _suspend_tab(self, index: int):
        """Destroy the web view for a tab, keeping only metadata."""
        view = self._active_views.pop(index, None)
        if view:
            state = self._tab_states.get(index)
            if state:
                state.url = view.url().toString()
                state.title = view.title() or state.title
            view.setParent(None)
            view.page().deleteLater()
            view.deleteLater()

    def _sweep_tabs(self):
        """Periodic sweep: suspend tabs idle too long."""
        now = time.time()
        current = self.currentIndex()
        to_suspend = []

        for idx, view in list(self._active_views.items()):
            if idx == current:
                continue
            state = self._tab_states.get(idx)
            if state and (now - state.last_active) > self.SUSPEND_AFTER_SEC:
                to_suspend.append(idx)

        for idx in to_suspend:
            self._suspend_tab(idx)

    # ── Tab Operations ────────────────────────────────────────────────

    def close_tab(self, index: int):
        if self.count() <= 1:
            self.add_tab()

        self._suspend_tab(index)
        self._tab_states.pop(index, None)
        self.removeTab(index)

        # Re-index states and views
        new_states = {}
        new_views = {}
        for old_idx in sorted(self._tab_states.keys()):
            new_idx = old_idx if old_idx < index else old_idx - 1
            if old_idx != index:
                new_states[new_idx] = self._tab_states[old_idx]
                if old_idx in self._active_views:
                    new_views[new_idx] = self._active_views[old_idx]
        self._tab_states = new_states
        self._active_views = new_views

        self.tab_count_changed.emit(self.count())
        if self._theme:
            self._theme.play_sound("tabClose")

    def close_other_tabs(self, keep_index: int):
        indices = [i for i in range(self.count()) if i != keep_index]
        for idx in reversed(indices):
            self.close_tab(idx)

    def duplicate_tab(self, index: int):
        state = self._tab_states.get(index)
        if state:
            self.add_tab(state.url, state.title)

    # ── Context Menu ──────────────────────────────────────────────────

    def _tab_context_menu(self, pos):
        idx = self.tabBar().tabAt(pos)
        if idx < 0:
            return
        menu = QMenu(self)
        menu.addAction("🔄 Reload", lambda: self._reload_tab(idx))
        menu.addAction("📋 Duplicate", lambda: self.duplicate_tab(idx))
        menu.addSeparator()
        menu.addAction("❌ Close", lambda: self.close_tab(idx))
        menu.addAction("❌ Close Others", lambda: self.close_other_tabs(idx))
        menu.exec(self.tabBar().mapToGlobal(pos))

    def _reload_tab(self, index: int):
        view = self._active_views.get(index)
        if view:
            view.reload()

    # ── Accessors ─────────────────────────────────────────────────────

    def current_view(self) -> Optional[AprilWebView]:
        return self._active_views.get(self.currentIndex())

    def current_url(self) -> str:
        view = self.current_view()
        if view:
            return view.url().toString()
        state = self._tab_states.get(self.currentIndex())
        return state.url if state else ""

    def current_title(self) -> str:
        view = self.current_view()
        if view:
            return view.title()
        state = self._tab_states.get(self.currentIndex())
        return state.title if state else ""

    def get_all_tab_states(self) -> list[dict]:
        """Serialize all tab states for session save."""
        states = []
        for idx in range(self.count()):
            s = self._tab_states.get(idx)
            if s:
                states.append({"url": s.url, "title": s.title})
        return states

    def restore_session(self, tabs: list[dict]):
        """Restore tabs from a saved session."""
        for tab in tabs:
            self.add_tab(tab.get("url", ""), tab.get("title", "New Tab"))
