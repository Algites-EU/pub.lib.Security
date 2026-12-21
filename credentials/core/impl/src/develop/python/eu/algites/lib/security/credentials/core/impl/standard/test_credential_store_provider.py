from eu.algites.lib.security.credentials.core.aic_credential_store_availability import AIcCredentialStoreAvailability
from eu.algites.lib.security.credentials.core.impl.standard.aic_credential_store_provider import AIcCredentialStoreProvider
from eu.algites.lib.security.credentials.core.aii_credential_store import AIiCredentialStore


class _MemoryStore(AIiCredentialStore):
    def __init__(self, store_id: str, priority: int):
        self._id = store_id
        self._priority = priority
        self.values = {}

    @property
    def id(self) -> str:
        return self._id

    @property
    def priority(self) -> int:
        return self._priority

    def availability(self) -> AIcCredentialStoreAvailability:
        return AIcCredentialStoreAvailability.available("available")

    def read(self, storage_key: str) -> bytes | None:
        value = self.values.get(storage_key)
        return None if value is None else bytes(value)

    def write(self, storage_key: str, value: bytes) -> None:
        self.values[storage_key] = bytes(value)

    def delete(self, storage_key: str) -> None:
        self.values.pop(storage_key, None)


def test_uses_highest_priority_store():
    low = _MemoryStore("low", 10)
    high = _MemoryStore("high", 20)
    provider = AIcCredentialStoreProvider((low, high))
    provider.write_credential_document(b'{"profile":{}}')
    assert AIcCredentialStoreProvider.CREDENTIAL_DOCUMENT_STORAGE_KEY not in low.values
    assert provider.read_credential_document() == b'{"profile":{}}'


def test_default_constructor_discovers_installed_store_entry_points(monkeypatch):
    from importlib.metadata import EntryPoint, EntryPoints
    from eu.algites.lib.security.credentials.core.impl.standard import aic_credential_store_provider as module
    from unittest.mock import Mock
    store = _MemoryStore('discovered', 100)
    entry = EntryPoint(name='test-store', value='test:Store', group=AIcCredentialStoreProvider.ENTRY_POINT_GROUP)
    monkeypatch.setattr(module.metadata, 'entry_points', lambda: EntryPoints((entry,)))
    load = Mock(return_value=lambda: store)
    monkeypatch.setattr(EntryPoint, 'load', lambda self: load())
    provider = AIcCredentialStoreProvider()
    assert provider.require_available_store() is store
    load.assert_called_once()
    # Explicitly supplying an empty sequence continues to disable discovery.
    assert AIcCredentialStoreProvider(()).available_store() is None
    load.assert_called_once()
