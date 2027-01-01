"""Per-user storage for the Windows CLI. Only ciphertext reaches disk."""

import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import ConnectionFailure


class SessionStore:
    def __init__(self, directory: Path | None = None):
        self.root = directory or Path(os.environ["LOCALAPPDATA"]) / "ExperimentDesigner"
        self.path = self.root / "sessions.dpapi"

    @contextmanager
    def locked(self):
        """Serialize login and refresh, including rotation of the refresh token."""
        import msvcrt

        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / "sessions.lock").open("a+b") as lock:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise ConnectionFailure("Otra sesión está actualizando las credenciales.") from None
            # Closing this handle releases the lock, including on process exit.
            yield

    def read(self) -> dict:
        import pywintypes
        import win32crypt

        if not self.path.exists():
            return {"host_id": uuid.uuid4().urn, "profiles": {}}
        try:
            _, data = win32crypt.CryptUnprotectData(self.path.read_bytes(), None, None, None, 1)
            return json.loads(data)
        except (pywintypes.error, ValueError):
            raise ConnectionFailure("Windows no pudo abrir la sesión guardada.") from None

    def save(self, data: dict) -> None:
        import pywintypes
        import win32crypt

        try:
            # CRYPTPROTECT_UI_FORBIDDEN, scoped to the current Windows user.
            blob = win32crypt.CryptProtectData(
                json.dumps(data).encode(), "AI Experiment Designer", None, None, None, 1
            )
        except pywintypes.error:
            raise ConnectionFailure("Windows no pudo proteger las credenciales.") from None

        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            path.write_bytes(blob)
            os.replace(path, self.path)
        finally:
            path.unlink(missing_ok=True)
