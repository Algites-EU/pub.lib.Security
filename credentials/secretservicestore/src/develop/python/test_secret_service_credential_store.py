"""Validate Java-compatible Secret Service storage without opening a desktop bus."""
import base64
from types import SimpleNamespace

import pytest
from eu.algites.lib.security.credentials.store.impl.secretservice import aic_secret_service_credential_store as native
from eu.algites.lib.security.credentials.core.aix_credential_exception import AIxCredentialException


class _Item:
    def __init__(self, collection, attributes, value):
        self.collection, self.attributes, self.value = collection, attributes, value

    def is_locked(self):
        return False

    def get_secret(self):
        return self.value

    def delete(self):
        self.collection.items.remove(self)


class _Collection:
    def __init__(self):
        self.items = []
        self.locked = False
        self.dismiss_unlock = False

    def get_label(self):
        return 'Algites Credentials'

    def is_locked(self):
        return self.locked

    def unlock(self):
        self.locked = self.dismiss_unlock

    def search_items(self, attributes):
        return iter([item for item in self.items if item.attributes == attributes])

    def create_item(self, label, attributes, secret, replace, content_type):
        assert label.startswith('Algites credential ')
        assert replace and content_type == 'text/plain'
        self.items[:] = [item for item in self.items if item.attributes != attributes]
        item = _Item(self, attributes, secret)
        self.items.append(item)
        return item


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(native, 'sys', SimpleNamespace(platform='linux'))
    monkeypatch.setenv('DBUS_SESSION_BUS_ADDRESS', 'test-bus')
    collection = _Collection()
    connection = SimpleNamespace(close=lambda: None)
    module = SimpleNamespace(dbus_init=lambda: connection,
        check_service_availability=lambda connection: True,
        get_all_collections=lambda connection: iter([collection]))
    store = native.AIcSecretServiceCredentialStore()
    monkeypatch.setattr(store, '_module', lambda: module)
    store.test_collection, store.test_module = collection, module
    return store


@pytest.mark.parametrize('value', [b'', b'\x00\xff\x80binary\x00'])
def test_round_trip_uses_java_attributes_and_base64(store, value):
    assert store.read('secret/test') is None
    store.write('secret/test', b'old')
    store.write('secret/test', value)
    item, = store.test_collection.items
    assert item.attributes == {'application': 'Algites', 'storage-key': 'secret/test'}
    assert item.value == base64.b64encode(value)
    assert store.read('secret/test') == value
    store.delete('secret/test')
    store.delete('secret/test')
    assert store.read('secret/test') is None


def test_invalid_base64_is_rejected(store):
    store.write('secret/test', b'value')
    store.test_collection.items[0].value = b'!!invalid!!'
    with pytest.raises(AIxCredentialException, match='Base64'):
        store.read('secret/test')


def test_read_does_not_create_a_collection_but_write_does(store):
    store.test_module.get_all_collections = lambda connection: iter(())
    created = []
    def create(connection, label):
        created.append(label)
        return store.test_collection
    store.test_module.create_collection = create
    assert store.read('secret/test') is None
    store.delete('secret/test')
    assert created == []
    store.write('secret/test', b'value')
    assert created == ['Algites Credentials']


def test_dismissed_unlock_is_reported_as_locked(store):
    store.test_collection.locked = store.test_collection.dismiss_unlock = True
    with pytest.raises(AIxCredentialException, match='remains locked'):
        store.read('secret/test')


def test_availability_does_not_open_or_unlock_collections(store):
    def forbidden(connection):
        pytest.fail('Availability must not request a collection or unlock prompt')
    store.test_module.get_all_collections = forbidden
    assert store.availability().is_available


def test_foreign_platform_does_not_import_secretstorage(monkeypatch):
    monkeypatch.setattr(native, 'sys', SimpleNamespace(platform='win32'))
    store = native.AIcSecretServiceCredentialStore()
    monkeypatch.setattr(store, '_module', lambda: pytest.fail('Unexpected Linux dependency load'))
    assert not store.availability().is_available
