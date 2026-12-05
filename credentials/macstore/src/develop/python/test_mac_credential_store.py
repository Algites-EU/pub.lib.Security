"""Validate Keychain ownership, binary data and OSStatus handling through a fake API."""
import ctypes
from types import SimpleNamespace

import pytest
from eu.algites.lib.security.credentials.store.impl.macos import aic_mac_credential_store as native
from eu.algites.lib.security.credentials.core.aix_credential_exception import AIxCredentialException


class _Api:
    def __init__(self):
        self.values = {}
        self.selected = None
        self.allocations = []
        self.freed = self.released = 0
        self.write_status = 0

    def find(self, keychain, service_length, service, account_length, account, length, data, item):
        assert keychain is None and service == b'eu.algites.credentials'
        assert service_length == len(service) and account_length == len(account)
        self.selected = account
        if account not in self.values:
            return -25300
        if length is not None:
            value = self.values[account]
            buffer = ctypes.create_string_buffer(value)
            self.allocations.append(buffer)
            ctypes.cast(length, ctypes.POINTER(ctypes.c_uint32))[0] = len(value)
            ctypes.cast(data, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(buffer)
        if item is not None:
            ctypes.cast(item, ctypes.POINTER(ctypes.c_void_p))[0] = 123
        return 0

    def free(self, attributes, data):
        self.freed += 1
        self.allocations.clear()
        return 0

    def release(self, item):
        assert item.value == 123
        self.released += 1

    def add(self, keychain, service_length, service, account_length, account, length, value, item):
        if self.write_status == 0:
            self.values[account] = ctypes.string_at(value, length)
        return self.write_status

    def modify(self, item, attributes, length, value):
        assert item.value == 123 and attributes is None
        if self.write_status == 0:
            self.values[self.selected] = ctypes.string_at(value, length)
        return self.write_status

    def delete(self, item):
        assert item.value == 123
        del self.values[self.selected]
        return 0


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(native, 'sys', SimpleNamespace(platform='darwin'))
    store = native.AIcMacCredentialStore()
    store._api = _Api()
    return store


@pytest.mark.parametrize('value', [b'', b'\x00\xff\x80binary\x00'])
def test_binary_create_update_read_and_delete_release_native_objects(store, value):
    key = 'secret/příliš'
    assert store.read(key) is None
    store.write(key, b'old')
    store.write(key, value)
    assert store.read(key) == value
    assert store._api.freed == 1 and store._api.released == 1
    store.delete(key)
    store.delete(key)
    assert store._api.released == 2
    assert store.read(key) is None


def test_update_failure_scrubs_buffer_and_releases_item(store, monkeypatch):
    store.write('secret/test', b'original')
    store._api.write_status = -25293
    buffers = []
    create = ctypes.create_string_buffer
    def tracked(*args):
        buffer = create(*args)
        buffers.append(buffer)
        return buffer
    monkeypatch.setattr(native.ctypes, 'create_string_buffer', tracked)
    with pytest.raises(AIxCredentialException, match='OSStatus -25293'):
        store.write('secret/test', b'private')
    assert store._api.released == 1
    assert buffers[0].raw == b'\0' * 7
    assert store._api.values[b'secret/test'] == b'original'


def test_foreign_platform_does_not_load_security_framework(monkeypatch):
    monkeypatch.setattr(native, 'sys', SimpleNamespace(platform='linux'))
    store = native.AIcMacCredentialStore()
    assert not store.availability().is_available
    assert store._api is None
    with pytest.raises(AIxCredentialException, match='only on macOS'):
        store.read('secret/test')
