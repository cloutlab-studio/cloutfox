"""Encryption, the master password and self-destruct."""

from __future__ import annotations

from collections.abc import Callable

from ...core.strings import get_string
from ...services.security.profile_data import ProfileDataError, work_in_ram
from ...services.security.vault import VaultError
from .common import (
    _error,
)


class SecurityMixin:
    # --- encryption -----------------------------------------------------------------

    def encryption_info(self, name: str) -> dict:
        data = self._c.profile_data
        return {
            "encrypted": data.is_encrypted(name),
            "key_by": data.key_by(name) if data.is_encrypted(name) else [],
            "needs_password": data.needs_password(name),
            "master": self._c.vault.enabled,
            "ram": work_in_ram(),
            "running": self._c.browser_launcher.is_running(name),
        }

    def profile_unlock(self, name: str, password: str) -> dict:
        if not self._c.profile_data.unlock(name, password):
            return _error(get_string("password_wrong"))
        self._changed()
        return {}

    def _security_work(self, name: str, work: Callable[[], None], done_key: str) -> dict:
        if self._c.browser_launcher.is_running(name):
            return _error(get_string("encryption_stop_first", name=name))
        try:
            work()
        except Exception as e:
            message = get_string("security_error", error=e)
            self._log(message)
            return _error(message)
        finally:
            self._changed()
        message = get_string(done_key, name=name)
        self._log(message)
        return {"message": message}

    def encrypt(self, name: str, password: str) -> dict:
        if not password and not self._c.vault.enabled:
            return _error(get_string("password_required"))
        self._log(get_string("encrypting", name=name))
        data = self._c.profile_data
        return self._security_work(
            name, lambda: data.encrypt(name, password or None), "encrypted_done"
        )

    def decrypt(self, name: str) -> dict:
        self._log(get_string("decrypting", name=name))
        data = self._c.profile_data
        return self._security_work(name, lambda: data.decrypt(name), "decrypted_done")

    def set_profile_password(self, name: str, password: str) -> dict:
        if not password and not self._c.vault.enabled:
            return _error(get_string("password_required"))
        data = self._c.profile_data
        return self._security_work(
            name, lambda: data.set_password(name, password or None), "profile_password_changed"
        )

    # --- master password and self-destruct ---------------------------------------------

    def security_info(self) -> dict:
        vault = self._c.vault
        return {"master": vault.enabled, "duress": vault.enabled and vault.has_duress}

    def enable_master(self, password: str) -> dict:
        try:
            key = self._c.security.enable_master(password)
        except (VaultError, ProfileDataError) as e:
            return _error(e)
        self._log(get_string("master_enabled"))
        self._changed()
        return {"key": key}

    def change_master(self, password: str) -> dict:
        try:
            self._c.security.change_master(password)
        except VaultError as e:
            return _error(e)
        self._log(get_string("master_changed"))
        return {}

    def new_recovery_key(self) -> dict:
        return {"key": self._c.vault.new_recovery_key()}

    def disable_master(self) -> dict:
        try:
            self._c.security.disable_master()
        except (VaultError, ProfileDataError) as e:
            message = get_string("security_error", error=e)
            self._log(message)
            return _error(message)
        self._log(get_string("master_disabled"))
        self._changed()
        return {}

    def set_duress(self, password: str | None) -> dict:
        try:
            self._c.security.set_duress(password or None)
        except VaultError as e:
            return _error(e)
        self._log(get_string("duress_set" if password else "duress_cleared"))
        return {}
