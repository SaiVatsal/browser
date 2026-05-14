"""
april/dns_filter.py — DNS-based adult content blocker for April browser.
"""
import os, threading, time
from pathlib import Path
from typing import Optional
from urllib.request import urlopen
from urllib.error import URLError

BLOCKLIST_URL = "https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/porn-only/hosts"
UPDATE_INTERVAL = 604800

class DNSFilter:
    def __init__(self, data_dir=None):
        if data_dir:
            self.data_dir = Path(data_dir)
        else:
            appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
            self.data_dir = Path(appdata) / "April" / "filters"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._enabled = True
        self._blocked_domains: set[str] = set()
        self._custom_blocked: set[str] = set()
        self._custom_allowed: set[str] = set()
        self._load_blocklist()
        t = threading.Thread(target=self._update_loop, daemon=True)
        t.start()

    def _load_blocklist(self):
        f = self.data_dir / "adult_hosts.txt"
        if f.exists():
            self._parse_hosts(f)
        else:
            self._download()

    def _parse_hosts(self, fp):
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split()
                    if len(parts) >= 2:
                        d = parts[1].lower().strip()
                        if d and d != "localhost":
                            self._blocked_domains.add(d)
            print(f"[April DNS] Loaded {len(self._blocked_domains)} blocked domains")
        except Exception as e:
            print(f"[April DNS] Parse error: {e}")

    def _download(self):
        fp = self.data_dir / "adult_hosts.txt"
        try:
            data = urlopen(BLOCKLIST_URL, timeout=60).read()
            fp.write_bytes(data)
            self._parse_hosts(fp)
        except Exception as e:
            print(f"[April DNS] Download failed: {e}")

    def _update_loop(self):
        while True:
            time.sleep(UPDATE_INTERVAL)
            try:
                self._download()
            except Exception:
                pass

    def is_blocked(self, hostname: str) -> bool:
        if not self._enabled:
            return False
        hostname = hostname.lower().strip()
        if hostname in self._custom_allowed:
            return False
        if hostname in self._custom_blocked:
            return True
        parts = hostname.split(".")
        for i in range(len(parts)):
            if ".".join(parts[i:]) in self._blocked_domains:
                return True
        return False

    @property
    def enabled(self):
        return self._enabled

    @enabled.setter
    def enabled(self, v):
        self._enabled = v

    def add_blocked(self, d):
        self._custom_blocked.add(d.lower())

    def add_allowed(self, d):
        self._custom_allowed.add(d.lower())

    def remove_blocked(self, d):
        self._custom_blocked.discard(d.lower())

    def remove_allowed(self, d):
        self._custom_allowed.discard(d.lower())
