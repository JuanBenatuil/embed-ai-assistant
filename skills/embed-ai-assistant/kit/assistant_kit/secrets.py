"""API keys, in the system keychain (Windows Credential Manager, macOS Keychain). Never in a file or the page."""

from .engine import EngineError


class Keychain:
    def __init__(self, service: str):
        self._service = service

    def get(self, name: str) -> str | None:
        import keyring

        try:
            return keyring.get_password(self._service, name)
        except keyring.errors.KeyringError:
            return None

    def set(self, name: str, key: str) -> None:
        import keyring

        try:
            if key:
                keyring.set_password(self._service, name, key)
            elif keyring.get_password(self._service, name) is not None:
                keyring.delete_password(self._service, name)
        except keyring.errors.KeyringError as error:
            raise EngineError(f"The system keychain did not take the key ({error}).") from error
