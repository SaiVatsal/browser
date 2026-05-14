"""
april/https_enforcer.py — HTTPS-only enforcement for April browser.
Instead of redirecting (which breaks QtWebEngine's request pipeline),
we simply allow HTTPS and block plain HTTP for sub-resources.
Main-frame HTTP navigations are handled at the page level.
"""


class HTTPSEnforcer:
    """Ensures HTTPS is preferred. Does NOT use info.redirect() to avoid
    breaking QtWebEngine's network stack."""

    def __init__(self):
        self._enabled = True
        self._blocks = 0

    def enforce(self, info) -> bool:
        """Check request. Only blocks insecure sub-resource loads.
        Main-frame navigations are left alone (the URL bar shows the warning)."""
        if not self._enabled:
            return False

        url = info.requestUrl()

        # Only block HTTP sub-resources (images, scripts, etc.)
        # Main-frame navigations (typing http://...) are allowed through
        # so the page can load — the URL bar will show ⚠️ warning
        resource_type = info.resourceType()

        # ResourceType 0 = MainFrame, 7 = SubFrame — let these through
        if url.scheme() == "http" and resource_type not in (0, 7):
            # Block insecure sub-resource loads (mixed content)
            info.block(True)
            self._blocks += 1
            return True

        return False

    @property
    def enabled(self):
        return self._enabled

    @enabled.setter
    def enabled(self, v):
        self._enabled = v

    @property
    def total_blocks(self):
        return self._blocks
