"""
april/ad_blocker.py — EasyList-based ad blocker for April browser.

Uses QWebEngineUrlRequestInterceptor to block ad/tracking requests
based on EasyList filter rules parsed by adblockparser.
Includes auto-update of the filter list every 24 hours.
"""

import os
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.request import urlopen, Request
from urllib.error import URLError

from PyQt6.QtWebEngineCore import QWebEngineUrlRequestInterceptor
from PyQt6.QtCore import QUrl

try:
    from adblockparser import AdblockRules
    HAS_ADBLOCK = True
except ImportError:
    HAS_ADBLOCK = False


# EasyList download URL
EASYLIST_URL = "https://easylist.to/easylist/easylist.txt"
EASYLIST_PRIVACY_URL = "https://easylist.to/easylist/easyprivacy.txt"

# Update interval: 24 hours
UPDATE_INTERVAL = 86400


class AdBlocker(QWebEngineUrlRequestInterceptor):
    """
    Intercepts all network requests and blocks those matching
    EasyList ad-blocking rules.
    
    Features:
    - EasyList + EasyPrivacy filter parsing
    - Per-tab blocked request counting
    - Per-site enable/disable toggle
    - Background auto-update every 24h
    """

    def __init__(self, filters_dir: Optional[str] = None, parent=None):
        super().__init__(parent)

        if filters_dir:
            self.filters_dir = Path(filters_dir)
        else:
            self.filters_dir = Path(__file__).parent / "resources" / "filters"

        self.filters_dir.mkdir(parents=True, exist_ok=True)

        self._enabled = True
        self._rules: Optional[AdblockRules] = None
        self._blocked_counts: dict[int, int] = {}  # tab_id -> count
        self._disabled_sites: set[str] = set()  # hostnames where blocking is off
        self._total_blocked = 0

        # Load rules
        self._load_rules()

        # Start background updater
        self._update_thread = threading.Thread(
            target=self._auto_update_loop,
            daemon=True,
            name="AdBlockUpdater"
        )
        self._update_thread.start()

    # ── Rule Loading ──────────────────────────────────────────────────

    def _load_rules(self, allow_download=True):
        """Load and parse EasyList rules from disk."""
        if not HAS_ADBLOCK:
            print("[April AdBlock] adblockparser not installed — ad blocking disabled")
            return

        all_rules = []

        for filename in ("easylist.txt", "easyprivacy.txt"):
            filepath = self.filters_dir / filename
            if filepath.exists():
                try:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        lines = f.readlines()
                    # Filter out comments and empty lines for performance
                    rules = [
                        line.strip() for line in lines
                        if line.strip() and not line.startswith("!")
                        and not line.startswith("[")
                    ]
                    all_rules.extend(rules)
                except Exception as e:
                    print(f"[April AdBlock] Error loading {filename}: {e}")

        if all_rules:
            try:
                self._rules = AdblockRules(all_rules, use_re2=False)
                print(f"[April AdBlock] Loaded {len(all_rules)} filter rules")
            except Exception as e:
                print(f"[April AdBlock] Error parsing rules: {e}")
        elif allow_download:
            print("[April AdBlock] No filter rules found — downloading EasyList...")
            self._download_filters()
            # Try loading again WITHOUT allowing another download
            self._load_rules(allow_download=False)
        else:
            print("[April AdBlock] No filter rules available — ad blocking disabled")

    def _download_filters(self):
        """Download EasyList and EasyPrivacy filter lists."""
        for url, filename in [
            (EASYLIST_URL, "easylist.txt"),
            (EASYLIST_PRIVACY_URL, "easyprivacy.txt"),
        ]:
            filepath = self.filters_dir / filename
            try:
                print(f"[April AdBlock] Downloading {filename}...")
                req = Request(url, headers={
                    "User-Agent": "April Browser/1.0 (adblock updater)"
                })
                response = urlopen(req, timeout=30)
                data = response.read()
                filepath.write_bytes(data)
                print(f"[April AdBlock] Downloaded {filename} ({len(data)} bytes)")
            except (URLError, Exception) as e:
                print(f"[April AdBlock] Failed to download {filename}: {e}")

    def _auto_update_loop(self):
        """Background thread that updates filter lists every 24h."""
        while True:
            time.sleep(UPDATE_INTERVAL)
            try:
                self._download_filters()
                self._load_rules(allow_download=False)
            except Exception:
                pass

    # ── Request Interception ──────────────────────────────────────────

    def interceptRequest(self, info):
        """
        Called for every network request. Block if it matches ad rules.
        """
        self.check_request(info)

    def check_request(self, info):
        """Check a request against ad-block rules. Called by CombinedInterceptor."""
        if not self._enabled or not self._rules:
            return

        request_url = info.requestUrl().toString()
        first_party = info.firstPartyUrl().host()

        # Skip if ad blocking is disabled for this site
        if first_party in self._disabled_sites:
            return

        # Check against rules
        try:
            if self._rules.should_block(request_url):
                info.block(True)
                self._total_blocked += 1
        except Exception:
            pass  # Never let a filter error crash browsing

    # ── Public API ────────────────────────────────────────────────────

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool):
        self._enabled = value

    @property
    def total_blocked(self) -> int:
        return self._total_blocked

    def disable_for_site(self, hostname: str):
        """Disable ad blocking for a specific site."""
        self._disabled_sites.add(hostname)

    def enable_for_site(self, hostname: str):
        """Re-enable ad blocking for a specific site."""
        self._disabled_sites.discard(hostname)

    def is_site_disabled(self, hostname: str) -> bool:
        return hostname in self._disabled_sites

    def get_disabled_sites(self) -> set[str]:
        return self._disabled_sites.copy()

    def set_disabled_sites(self, sites: set[str]):
        self._disabled_sites = sites
