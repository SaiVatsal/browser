"""
april/browser_window.py — Main browser window for April.
"""
from PyQt6.QtCore import Qt, QUrl, QSize
from PyQt6.QtGui import QAction, QKeySequence, QIcon
from PyQt6.QtWidgets import (
    QMainWindow, QToolBar, QToolButton, QWidget, QApplication,
    QVBoxLayout, QHBoxLayout, QLabel, QStatusBar, QMenuBar
)
from PyQt6.QtWebEngineCore import (
    QWebEngineProfile, QWebEngineUrlRequestInterceptor
)

from april.tab_manager import TabManager
from april.url_bar import UrlBar
from april.favorites_bar import FavoritesBar
from april.ad_blocker import AdBlocker
from april.dns_filter import DNSFilter
from april.https_enforcer import HTTPSEnforcer
from april.theme_engine import ThemeEngine
from april.encrypted_store import EncryptedStore
from april.settings_dialog import SettingsDialog
from april.security import harden_web_settings, is_debug_key


class CombinedInterceptor(QWebEngineUrlRequestInterceptor):
    """Combines HTTPS enforcement and ad blocking in a single interceptor."""

    def __init__(self, https_enforcer, ad_blocker, parent=None):
        super().__init__(parent)
        self._https = https_enforcer
        self._adblock = ad_blocker

    def interceptRequest(self, info):
        self._https.enforce(info)
        self._adblock.check_request(info)


class BrowserWindow(QMainWindow):
    """Main April browser window."""

    def __init__(self, theme: ThemeEngine, store: EncryptedStore):
        super().__init__()
        self._theme = theme
        self._store = store
        self._home_url = "https://duckduckgo.com"
        self._connected_view = None  # Track which view has signals connected

        self.setWindowTitle("April")
        self.setMinimumSize(1024, 700)
        self.resize(1400, 900)

        # Initialize profile
        self._profile = QWebEngineProfile.defaultProfile()
        harden_web_settings(self._profile.settings())

        # Initialize security components
        self._dns_filter = DNSFilter()
        self._https_enforcer = HTTPSEnforcer()
        self._https_enforcer.enabled = False  # Off by default — most sites are HTTPS already
        self._ad_blocker = AdBlocker(parent=self)

        # Combined interceptor (proper subclass, not monkey-patch)
        self._interceptor = CombinedInterceptor(
            self._https_enforcer, self._ad_blocker, parent=self
        )
        self._profile.setUrlRequestInterceptor(self._interceptor)

        # Build UI
        self._setup_menu_bar()
        self._setup_nav_toolbar()
        self._setup_url_bar()
        self._setup_favorites_bar()
        self._setup_tab_manager()
        self._setup_status_bar()

        # Load settings
        self._load_settings()

        # Open initial tab
        self._tab_manager.add_tab(self._home_url, "Home")

    # ── Menu Bar ──────────────────────────────────────────────────────

    def _setup_menu_bar(self):
        mb = self.menuBar()

        # File menu
        file_menu = mb.addMenu("&File")
        a = file_menu.addAction("New Tab")
        a.setShortcut(QKeySequence("Ctrl+T"))
        a.triggered.connect(self._new_tab)
        a = file_menu.addAction("Close Tab")
        a.setShortcut(QKeySequence("Ctrl+W"))
        a.triggered.connect(self._close_current_tab)
        file_menu.addSeparator()
        a = file_menu.addAction("Settings")
        a.setShortcut(QKeySequence("Ctrl+,"))
        a.triggered.connect(self._open_settings)
        file_menu.addSeparator()
        a = file_menu.addAction("Exit")
        a.setShortcut(QKeySequence("Alt+F4"))
        a.triggered.connect(self.close)

        # Navigation menu
        nav_menu = mb.addMenu("&Navigation")
        a = nav_menu.addAction("Back")
        a.setShortcut(QKeySequence("Alt+Left"))
        a.triggered.connect(self._go_back)
        a = nav_menu.addAction("Forward")
        a.setShortcut(QKeySequence("Alt+Right"))
        a.triggered.connect(self._go_forward)
        a = nav_menu.addAction("Reload")
        a.setShortcut(QKeySequence("F5"))
        a.triggered.connect(self._reload)
        a = nav_menu.addAction("Home")
        a.setShortcut(QKeySequence("Alt+Home"))
        a.triggered.connect(self._go_home)

        # View menu
        view_menu = mb.addMenu("&View")
        a = view_menu.addAction("Focus URL Bar")
        a.setShortcut(QKeySequence("Ctrl+L"))
        a.triggered.connect(self._focus_url)
        a = view_menu.addAction("Zoom In")
        a.setShortcut(QKeySequence("Ctrl+="))
        a.triggered.connect(self._zoom_in)
        a = view_menu.addAction("Zoom Out")
        a.setShortcut(QKeySequence("Ctrl+-"))
        a.triggered.connect(self._zoom_out)

    # ── Navigation Toolbar ────────────────────────────────────────────

    def _setup_nav_toolbar(self):
        nav = QToolBar("Navigation")
        nav.setObjectName("navToolbar")
        nav.setMovable(False)
        nav.setIconSize(QSize(20, 20))

        self._back_btn = QToolButton()
        self._back_btn.setText("◀")
        self._back_btn.setToolTip("Back (Alt+←)")
        self._back_btn.clicked.connect(self._go_back)
        nav.addWidget(self._back_btn)

        self._fwd_btn = QToolButton()
        self._fwd_btn.setText("▶")
        self._fwd_btn.setToolTip("Forward (Alt+→)")
        self._fwd_btn.clicked.connect(self._go_forward)
        nav.addWidget(self._fwd_btn)

        self._reload_btn = QToolButton()
        self._reload_btn.setText("⟳")
        self._reload_btn.setToolTip("Reload (F5)")
        self._reload_btn.clicked.connect(self._reload)
        nav.addWidget(self._reload_btn)

        self._home_btn = QToolButton()
        self._home_btn.setText("🏠")
        self._home_btn.setToolTip("Home")
        self._home_btn.clicked.connect(self._go_home)
        nav.addWidget(self._home_btn)

        nav.addSeparator()

        # URL bar
        self._url_bar = UrlBar()
        self._url_bar.url_submitted.connect(self._navigate)
        nav.addWidget(self._url_bar)

        nav.addSeparator()

        # Favorite star
        self._star_btn = QToolButton()
        self._star_btn.setText("☆")
        self._star_btn.setToolTip("Add to favorites")
        self._star_btn.clicked.connect(self._toggle_favorite)
        nav.addWidget(self._star_btn)

        nav.addSeparator()

        # Ad blocker toggle
        self._adblock_btn = QToolButton()
        self._adblock_btn.setText("🛡️ Ads: ON")
        self._adblock_btn.setToolTip("Toggle Ad Blocker")
        self._adblock_btn.setCheckable(True)
        self._adblock_btn.setChecked(True)
        self._adblock_btn.setObjectName("adblockToggle")
        self._adblock_btn.setStyleSheet(
            "QToolButton:checked { background: #238636; color: white; border-radius: 4px; padding: 4px 8px; }"
            "QToolButton { background: #da3633; color: white; border-radius: 4px; padding: 4px 8px; }"
        )
        self._adblock_btn.toggled.connect(self._toggle_adblock)
        nav.addWidget(self._adblock_btn)

        # 18+ content filter toggle
        self._nsfw_btn = QToolButton()
        self._nsfw_btn.setText("🔞 18+: OFF")
        self._nsfw_btn.setToolTip("Toggle Adult Content Filter (OFF = blocked)")
        self._nsfw_btn.setCheckable(True)
        self._nsfw_btn.setChecked(False)  # OFF = content is blocked
        self._nsfw_btn.setObjectName("nsfwToggle")
        self._nsfw_btn.setStyleSheet(
            "QToolButton:checked { background: #da3633; color: white; border-radius: 4px; padding: 4px 8px; }"
            "QToolButton { background: #238636; color: white; border-radius: 4px; padding: 4px 8px; }"
        )
        self._nsfw_btn.toggled.connect(self._toggle_nsfw_filter)
        nav.addWidget(self._nsfw_btn)

        nav.addSeparator()

        # Settings button
        self._settings_btn = QToolButton()
        self._settings_btn.setText("⚙️")
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.clicked.connect(self._open_settings)
        nav.addWidget(self._settings_btn)

        # Tab count badge
        self._tab_count_label = QLabel(" 1 ")
        self._tab_count_label.setObjectName("tabCountBadge")
        self._tab_count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tab_count_label.setToolTip("Open tabs")
        self._tab_count_label.setStyleSheet(
            "background: #1f6feb; color: white; border-radius: 10px; "
            "padding: 2px 8px; font-weight: bold; font-size: 11px;"
        )
        nav.addWidget(self._tab_count_label)

        self.addToolBar(nav)

    def _setup_url_bar(self):
        pass  # Already in nav toolbar

    # ── Favorites Bar ─────────────────────────────────────────────────

    def _setup_favorites_bar(self):
        self._fav_bar = FavoritesBar(encrypted_store=self._store, parent=self)
        self._fav_bar.favorite_clicked.connect(self._navigate)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self._fav_bar)

    # ── Tab Manager ───────────────────────────────────────────────────

    def _setup_tab_manager(self):
        self._tab_manager = TabManager(
            profile=self._profile,
            dns_filter=self._dns_filter,
            theme_engine=self._theme,
            parent=self
        )
        self._tab_manager.currentChanged.connect(self._on_tab_switched)
        self._tab_manager.tab_count_changed.connect(self._update_tab_count)
        self.setCentralWidget(self._tab_manager)

    # ── Status Bar ────────────────────────────────────────────────────

    def _setup_status_bar(self):
        sb = QStatusBar()
        self._status_label = QLabel("Ready")
        sb.addWidget(self._status_label, 1)

        self._security_label = QLabel("🔒 Secure")
        sb.addPermanentWidget(self._security_label)

        self._blocker_label = QLabel(f"🛡️ {self._ad_blocker.total_blocked} ads blocked")
        sb.addPermanentWidget(self._blocker_label)

        self.setStatusBar(sb)

    # ── Navigation Actions ────────────────────────────────────────────

    def _navigate(self, url: QUrl):
        view = self._tab_manager.current_view()
        if view:
            view.load(url)
        else:
            self._tab_manager.add_tab(url.toString())

    def _go_back(self):
        v = self._tab_manager.current_view()
        if v:
            v.back()

    def _go_forward(self):
        v = self._tab_manager.current_view()
        if v:
            v.forward()

    def _reload(self):
        v = self._tab_manager.current_view()
        if v:
            v.reload()

    def _go_home(self):
        self._navigate(QUrl(self._home_url))

    def _new_tab(self):
        self._tab_manager.add_tab(self._home_url, "New Tab")

    def _close_current_tab(self):
        self._tab_manager.close_tab(self._tab_manager.currentIndex())

    def _focus_url(self):
        self._url_bar.focus_input()

    def _zoom_in(self):
        v = self._tab_manager.current_view()
        if v:
            v.setZoomFactor(v.zoomFactor() + 0.1)

    def _zoom_out(self):
        v = self._tab_manager.current_view()
        if v:
            v.setZoomFactor(max(0.25, v.zoomFactor() - 0.1))

    # ── Tab Events ────────────────────────────────────────────────────

    def _on_tab_switched(self, index: int):
        # Disconnect signals from the previous view to prevent accumulation
        if self._connected_view is not None:
            try:
                self._connected_view.urlChanged.disconnect(self._url_bar.set_url)
            except (TypeError, RuntimeError):
                pass
            try:
                self._connected_view.titleChanged.disconnect(self._on_title_update)
            except (TypeError, RuntimeError):
                pass
            try:
                self._connected_view.loadProgress.disconnect(self._url_bar.set_progress)
            except (TypeError, RuntimeError):
                pass
            self._connected_view = None

        view = self._tab_manager.current_view()
        if view:
            url = view.url()
            self._url_bar.set_url(url)
            title = view.title() or "April"
            self.setWindowTitle(f"{title} — April")
            view.urlChanged.connect(self._url_bar.set_url)
            view.titleChanged.connect(self._on_title_update)
            view.loadProgress.connect(self._url_bar.set_progress)
            self._connected_view = view

    def _on_title_update(self, title: str):
        self.setWindowTitle(f"{title} — April")

    def _update_tab_count(self, count: int):
        self._tab_count_label.setText(f" {count} ")

    # ── Favorites ─────────────────────────────────────────────────────

    def _toggle_favorite(self):
        url = self._tab_manager.current_url()
        title = self._tab_manager.current_title()
        if url:
            self._fav_bar.add_favorite(title or url, url)
            self._star_btn.setText("★")

    # ── Ad Blocker & Content Filter Toggles ────────────────────────────

    def _toggle_adblock(self, checked: bool):
        """Toggle ad blocker on/off."""
        self._ad_blocker.enabled = checked
        if checked:
            self._adblock_btn.setText("🛡️ Ads: ON")
            self._adblock_btn.setToolTip("Ad Blocker is ON — click to disable")
        else:
            self._adblock_btn.setText("🛡️ Ads: OFF")
            self._adblock_btn.setToolTip("Ad Blocker is OFF — click to enable")

    def _toggle_nsfw_filter(self, checked: bool):
        """Toggle 18+ content filter. Checked = allow adult content."""
        self._dns_filter.enabled = not checked  # checked means ALLOW 18+
        if checked:
            self._nsfw_btn.setText("🔞 18+: ON")
            self._nsfw_btn.setToolTip("Adult content ALLOWED — click to block")
        else:
            self._nsfw_btn.setText("🔞 18+: OFF")
            self._nsfw_btn.setToolTip("Adult content BLOCKED — click to allow")

    # ── Settings ──────────────────────────────────────────────────────

    def _open_settings(self):
        dlg = SettingsDialog(theme_engine=self._theme, store=self._store, parent=self)
        dlg.settings_changed.connect(self._apply_settings)
        dlg.exec()

    def _apply_settings(self, changes: dict):
        if "theme" in changes and self._theme:
            self._theme.load_theme(changes["theme"])
            self._theme.apply(QApplication.instance())

        if "adblock_enabled" in changes:
            self._ad_blocker.enabled = changes["adblock_enabled"]

        if "dns_filter_enabled" in changes:
            self._dns_filter.enabled = changes["dns_filter_enabled"]

        if "https_enforced" in changes:
            self._https_enforcer.enabled = changes["https_enforced"]

        if "search_engine" in changes:
            self._url_bar.set_search_engine(changes["search_engine"])

        if "home_url" in changes:
            self._home_url = changes["home_url"]

        # Apply color overrides
        overrides = {}
        for k, v in changes.items():
            if k.startswith("color_"):
                overrides[k[6:]] = v
        if overrides and self._theme:
            self._theme.set_custom_overrides(overrides)

    def _load_settings(self):
        settings = self._store.load("settings", {})
        if settings:
            self._apply_settings(settings)

    # ── Session Management ────────────────────────────────────────────

    def _save_session(self):
        states = self._tab_manager.get_all_tab_states()
        self._store.save("sessions", states)

    def _restore_session(self):
        states = self._store.load("sessions", [])
        if states:
            self._tab_manager.restore_session(states)
            return True
        return False

    # ── Key Event Blocking ────────────────────────────────────────────

    def keyPressEvent(self, event):
        if is_debug_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    # ── Close Event ───────────────────────────────────────────────────

    def closeEvent(self, event):
        self._save_session()
        super().closeEvent(event)
