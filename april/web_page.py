"""
april/web_page.py — Hardened QWebEnginePage subclass for April browser.

Handles:
- Popup routing to the tab manager
- Strict certificate error rejection
- Console message suppression
- Navigation request filtering (DNS filter hook)
"""

from PyQt6.QtCore import QUrl, pyqtSignal
from PyQt6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineCertificateError,
)


class AprilWebPage(QWebEnginePage):
    """
    Security-hardened web page that rejects invalid certs,
    routes popups through the tab manager, and integrates
    with the DNS content filter.
    """

    # Signal emitted when a new window is requested (popup, target=_blank)
    new_tab_requested = pyqtSignal(QUrl)

    # Signal emitted when navigation is blocked by DNS filter
    navigation_blocked = pyqtSignal(QUrl, str)  # url, reason

    def __init__(self, profile=None, parent=None):
        if profile:
            super().__init__(profile, parent)
        else:
            super().__init__(parent)

        self._dns_filter = None

    def set_dns_filter(self, dns_filter):
        """Attach a DNS filter instance for navigation checking."""
        self._dns_filter = dns_filter

    # ── Popup Handling ────────────────────────────────────────────────

    def createWindow(self, window_type):
        """
        Override createWindow to route all popups through our tab manager
        instead of letting Chromium spawn native windows.
        """
        # Create a temporary page to capture the URL
        temp_page = AprilWebPage(self.profile(), self)
        temp_page.urlChanged.connect(self._on_popup_url)
        return temp_page

    def _on_popup_url(self, url: QUrl):
        """Forward the popup URL to the tab manager via signal."""
        if url.isValid() and url.scheme() in ("http", "https"):
            self.new_tab_requested.emit(url)
        # Clean up the temporary page
        sender = self.sender()
        if sender:
            sender.deleteLater()

    # ── Certificate Enforcement ───────────────────────────────────────

    # Note: QtWebEngine ALREADY rejects invalid certificates by default.
    # We intentionally do NOT override certificateError() here because
    # doing so was breaking legitimate cert chains (YouTube CDN, etc.).
    # The default Chromium behavior is secure enough.

    # ── Navigation Filtering ──────────────────────────────────────────

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        """
        Filter navigation requests through the DNS content filter.
        Only applies to main-frame navigations.
        """
        if not is_main_frame:
            return True

        # Check DNS filter
        if self._dns_filter and url.scheme() in ("http", "https"):
            hostname = url.host()
            if self._dns_filter.is_blocked(hostname):
                self.navigation_blocked.emit(url, "Content blocked by April Safe Browsing")
                # Load the blocked page
                self._show_blocked_page(url)
                return False

        return True

    def _show_blocked_page(self, url: QUrl):
        """Display a styled blocked-content page."""
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <title>Content Blocked — April</title>
            <style>
                * {{ margin: 0; padding: 0; box-sizing: border-box; }}
                body {{
                    font-family: 'Segoe UI', Inter, system-ui, sans-serif;
                    background: linear-gradient(135deg, #0d1117 0%, #161b22 50%, #1a1e2e 100%);
                    color: #c9d1d9;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    min-height: 100vh;
                    padding: 20px;
                }}
                .container {{
                    text-align: center;
                    max-width: 520px;
                    animation: fadeIn 0.4s ease;
                }}
                @keyframes fadeIn {{
                    from {{ opacity: 0; transform: translateY(20px); }}
                    to {{ opacity: 1; transform: translateY(0); }}
                }}
                .shield {{
                    font-size: 72px;
                    margin-bottom: 24px;
                    filter: drop-shadow(0 0 20px rgba(248, 81, 73, 0.3));
                }}
                h1 {{
                    font-size: 28px;
                    font-weight: 600;
                    color: #f85149;
                    margin-bottom: 12px;
                }}
                p {{
                    font-size: 16px;
                    color: #8b949e;
                    line-height: 1.6;
                    margin-bottom: 8px;
                }}
                .url {{
                    font-family: 'Cascadia Code', Consolas, monospace;
                    font-size: 13px;
                    color: #484f58;
                    background: #0d1117;
                    padding: 8px 16px;
                    border-radius: 6px;
                    margin: 20px 0;
                    word-break: break-all;
                    border: 1px solid #21262d;
                }}
                .btn {{
                    display: inline-block;
                    margin-top: 24px;
                    padding: 12px 32px;
                    background: #1f6feb;
                    color: #fff;
                    border: none;
                    border-radius: 8px;
                    font-size: 15px;
                    font-weight: 500;
                    cursor: pointer;
                    text-decoration: none;
                    transition: background 0.2s;
                }}
                .btn:hover {{ background: #388bfd; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="shield">🛡️</div>
                <h1>Content Blocked</h1>
                <p>April Safe Browsing has prevented access to this page
                   because it may contain inappropriate content.</p>
                <div class="url">{url.toString()}</div>
                <p>If you believe this is an error, contact your administrator.</p>
                <a class="btn" href="javascript:history.back()">Go Back</a>
            </div>
        </body>
        </html>
        """
        self.setHtml(html, url)

    # ── Console Suppression ───────────────────────────────────────────

    def javaScriptConsoleMessage(self, level, message, line, source):
        """Suppress JavaScript console messages to prevent info leakage."""
        pass  # Silently ignore
