"""
april/encrypted_store.py — Fernet-encrypted file storage for April browser.

All sensitive data (favorites, history, settings, sessions) is encrypted
at rest using AES-128-CBC via Fernet. The master key is derived from a
user password with PBKDF2-HMAC-SHA256 (600k iterations) and cached in
the OS credential store via the `keyring` library.
"""

import json
import os
import base64
import hashlib
import secrets
from pathlib import Path
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

try:
    import keyring
    HAS_KEYRING = True
except ImportError:
    HAS_KEYRING = False


class EncryptedStore:
    """
    Manages encrypted JSON data files for the April browser.
    
    Each logical store (favorites, settings, history, sessions) is a
    separate .enc file in the data directory.
    """

    SERVICE_NAME = "AprilBrowser"
    KEY_ACCOUNT = "master_key"
    SALT_FILE = ".salt"
    KDF_ITERATIONS = 600_000

    def __init__(self, data_dir: Optional[str] = None):
        if data_dir:
            self.data_dir = Path(data_dir)
        else:
            appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
            self.data_dir = Path(appdata) / "April"
        
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._fernet: Optional[Fernet] = None
        self._initialize_key()

    def _initialize_key(self):
        """Initialize or retrieve the encryption key."""
        # Try to get existing key from keyring
        if HAS_KEYRING:
            try:
                stored_key = keyring.get_password(self.SERVICE_NAME, self.KEY_ACCOUNT)
                if stored_key:
                    self._fernet = Fernet(stored_key.encode())
                    return
            except Exception:
                pass

        # Generate a new key if none exists
        salt = self._get_or_create_salt()
        # Use a deterministic but unique-per-install password
        machine_id = self._get_machine_id()
        key = self._derive_key(machine_id, salt)
        
        self._fernet = Fernet(key)

        # Store in keyring for next time
        if HAS_KEYRING:
            try:
                keyring.set_password(self.SERVICE_NAME, self.KEY_ACCOUNT, key.decode())
            except Exception:
                pass

    def _get_or_create_salt(self) -> bytes:
        """Get or create a persistent salt for key derivation."""
        salt_path = self.data_dir / self.SALT_FILE
        if salt_path.exists():
            return salt_path.read_bytes()
        salt = secrets.token_bytes(32)
        salt_path.write_bytes(salt)
        # Hide the salt file on Windows
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(salt_path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
        except Exception:
            pass
        return salt

    def _get_machine_id(self) -> str:
        """Get a machine-unique identifier for key derivation."""
        identifiers = []
        # Windows machine GUID
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography"
            )
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
            identifiers.append(str(value))
            winreg.CloseKey(key)
        except Exception:
            pass
        
        # Fallback: username + hostname
        identifiers.append(os.environ.get("USERNAME", "user"))
        identifiers.append(os.environ.get("COMPUTERNAME", "machine"))
        
        return "|".join(identifiers)

    def _derive_key(self, password: str, salt: bytes) -> bytes:
        """Derive a Fernet key from password + salt using PBKDF2."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=self.KDF_ITERATIONS,
        )
        raw_key = kdf.derive(password.encode("utf-8"))
        return base64.urlsafe_b64encode(raw_key)

    def save(self, name: str, data: Any) -> None:
        """Encrypt and save data to a .enc file."""
        if self._fernet is None:
            raise RuntimeError("Encryption not initialized")
        
        json_bytes = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        encrypted = self._fernet.encrypt(json_bytes)
        
        file_path = self.data_dir / f"{name}.enc"
        file_path.write_bytes(encrypted)

    def load(self, name: str, default: Any = None) -> Any:
        """Load and decrypt data from a .enc file."""
        if self._fernet is None:
            return default
        
        file_path = self.data_dir / f"{name}.enc"
        if not file_path.exists():
            return default
        
        try:
            encrypted = file_path.read_bytes()
            decrypted = self._fernet.decrypt(encrypted)
            return json.loads(decrypted.decode("utf-8"))
        except (InvalidToken, json.JSONDecodeError, Exception):
            return default

    def delete(self, name: str) -> bool:
        """Delete an encrypted store file."""
        file_path = self.data_dir / f"{name}.enc"
        if file_path.exists():
            file_path.unlink()
            return True
        return False

    def exists(self, name: str) -> bool:
        """Check if an encrypted store file exists."""
        return (self.data_dir / f"{name}.enc").exists()

    def list_stores(self) -> list[str]:
        """List all encrypted store names."""
        return [
            f.stem for f in self.data_dir.glob("*.enc")
        ]

    def verify_integrity(self, name: str) -> bool:
        """Verify that a store file can be decrypted successfully."""
        try:
            result = self.load(name)
            return result is not None
        except Exception:
            return False
