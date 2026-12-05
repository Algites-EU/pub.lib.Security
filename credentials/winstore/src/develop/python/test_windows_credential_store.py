"""Exercise the WinCred boundary without accessing a user's credential manager."""
import ctypes
from types import SimpleNamespace

import pytest
from eu.algites.lib.security.credentials.store.impl.windows import aic_windows_credential_store as native
from eu.algites.lib.security.credentials.core.aix_credential_exception import AIxCredentialException


class _Api:
    def __init__(self):
        self.values = {}
        self.error = 1168
        self.freed = 0
        self.allocations = []
        self.fail_write = False

    def last_error(self):
        return self.error

    def write(self, pointer, flags):
        credential = ctypes.cast(pointer, ctypes.POINTER(native._Credential)).contents
        assert credential.Type == 1 and credential.Persist == 2 and flags == 0
        assert credential.TargetName == 'Algites/credential/' + credential.UserName
        if self.fail_write:
            return False
        self.values[credential.TargetName] = ctypes.string_at(credential.CredentialBlob,
                                                            credential.CredentialBlobSize)
        return True

    def read(self, target, kind, flags, output):
        assert kind == 1 and flags == 0
        if target not in self.values:
            return False
        value = self.values[target]
        buffer = ctypes.create_string_buffer(value)
        credential = native._Credential()
        credential.CredentialBlobSize = len(value)
        credential.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
        self.allocations.append((credential, buffer))
        ctypes.cast(output, ctypes.POINTER(ctypes.POINTER(native._Credential)))[0] = ctypes.pointer(credential)
        return True

    def free(self, pointer):
        self.freed += 1
        self.allocations.clear()

    def delete(self, target, kind, flags):
        assert kind == 1 and flags == 0
        return self.values.pop(target, None) is not None


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(native, 'sys', SimpleNamespace(platform='win32'))
    store = native.AIcWindowsCredentialStore()
    store._api = _Api()
    return store


@pytest.mark.parametrize('value', [b'', b'\x00\xff\x80binary\x00'])
def test_binary_round_trip_replacement_and_idempotent_delete(store, value):
    assert store.read('secret/test') is None
    store.write('secret/test', b'old')
    store.write('secret/test', value)
    assert store.read('secret/test') == value
    assert store._api.freed == 1
    store.delete('secret/test')
    store.delete('secret/test')
    assert store.read('secret/test') is None


def test_write_scrubs_its_native_buffer_on_failure(store, monkeypatch):
    buffers = []
    create = ctypes.create_string_buffer
    def tracked(*args):
        buffer = create(*args)
        buffers.append(buffer)
        return buffer
    monkeypatch.setattr(native.ctypes, 'create_string_buffer', tracked)
    store._api.fail_write = True
    store._api.error = 5
    with pytest.raises(AIxCredentialException, match='error 5'):
        store.write('secret/test', b'private')
    assert buffers[0].raw == b'\0' * 7


def test_read_and_delete_errors_are_not_reported_as_missing(store):
    store._api.error = 5
    with pytest.raises(AIxCredentialException, match='CredRead'):
        store.read('secret/test')
    with pytest.raises(AIxCredentialException, match='CredDelete'):
        store.delete('secret/test')


def test_foreign_platform_never_loads_advapi32(monkeypatch):
    monkeypatch.setattr(native, 'sys', SimpleNamespace(platform='linux'))
    store = native.AIcWindowsCredentialStore()
    assert not store.availability().is_available
    assert store._api is None
    with pytest.raises(AIxCredentialException, match='only on Windows'):
        store.read('secret/test')
