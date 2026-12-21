"""Windows generic credentials using the same targets and binary blobs as Java."""
from __future__ import annotations

import ctypes
import sys

from eu.algites.lib.security.credentials.core.aii_credential_store import AIiCredentialStore
from eu.algites.lib.security.credentials.core.aic_credential_store_availability import AIcCredentialStoreAvailability
from eu.algites.lib.security.credentials.core.ain_credential_store_availability_status import AInCredentialStoreAvailabilityStatus
from eu.algites.lib.security.credentials.core.aix_credential_exception import AIxCredentialException


class _FileTime(ctypes.Structure):
    _fields_ = [('low', ctypes.c_uint32), ('high', ctypes.c_uint32)]


class _Credential(ctypes.Structure):
    _fields_ = [
        ('Flags', ctypes.c_uint32), ('Type', ctypes.c_uint32),
        ('TargetName', ctypes.c_wchar_p), ('Comment', ctypes.c_wchar_p),
        ('LastWritten', _FileTime), ('CredentialBlobSize', ctypes.c_uint32),
        ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)),
        ('Persist', ctypes.c_uint32), ('AttributeCount', ctypes.c_uint32),
        ('Attributes', ctypes.c_void_p), ('TargetAlias', ctypes.c_wchar_p),
        ('UserName', ctypes.c_wchar_p),
    ]


class _WindowsApi:
    def __init__(self):
        locLibrary = ctypes.WinDLL('Advapi32', use_last_error=True)
        self.read = locLibrary.CredReadW
        self.read.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                              ctypes.POINTER(ctypes.POINTER(_Credential))]
        self.read.restype = ctypes.c_int32
        self.write = locLibrary.CredWriteW
        self.write.argtypes = [ctypes.POINTER(_Credential), ctypes.c_uint32]
        self.write.restype = ctypes.c_int32
        self.delete = locLibrary.CredDeleteW
        self.delete.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
        self.delete.restype = ctypes.c_int32
        self.free = locLibrary.CredFree
        self.free.argtypes = [ctypes.c_void_p]
        self.free.restype = None

    @staticmethod
    def last_error():
        return ctypes.get_last_error()


class AIcWindowsCredentialStore(AIiCredentialStore):
    """Lazily loaded Advapi32 backend; importing it is safe on every platform."""

    def __init__(self):
        self._api = None

    @property
    def id(self) -> str:
        return 'windows-credential-manager'

    @property
    def priority(self) -> int:
        return 100

    def availability(self) -> AIcCredentialStoreAvailability:
        if sys.platform != 'win32':
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.UNSUPPORTED_PLATFORM,
                'Windows Credential Manager is available only on Windows.')
        try:
            self._get_api()
        except (OSError, AttributeError):
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.MISSING_DEPENDENCY,
                'Windows Credential Manager native API could not be loaded.')
        return AIcCredentialStoreAvailability.available('Windows Credential Manager is available.')

    def _get_api(self):
        if self._api is None:
            self._api = _WindowsApi()
        return self._api

    def _require_api(self):
        locAvailability = self.availability()
        if not locAvailability.is_available:
            raise AIxCredentialException(locAvailability.message)
        return self._get_api()

    @staticmethod
    def _target(storage_key):
        if '\0' in storage_key:
            raise AIxCredentialException('Credential storage key must not contain a NUL character.')
        return 'Algites/credential/' + storage_key

    def read(self, storage_key: str) -> bytes | None:
        locApi = self._require_api()
        locCredential = ctypes.POINTER(_Credential)()
        if not locApi.read(self._target(storage_key), 1, 0, ctypes.byref(locCredential)):
            locError = locApi.last_error()
            if locError == 1168:
                return None
            raise AIxCredentialException(f'Windows CredRead failed with error {locError}.')
        try:
            locValue = locCredential.contents
            return ctypes.string_at(locValue.CredentialBlob, locValue.CredentialBlobSize)
        finally:
            locApi.free(locCredential)

    def write(self, storage_key: str, value: bytes) -> None:
        locApi = self._require_api()
        locBuffer = ctypes.create_string_buffer(value, max(1, len(value)))
        try:
            locCredential = _Credential()
            locCredential.Type = 1
            locCredential.TargetName = self._target(storage_key)
            locCredential.Comment = 'Algites credential profile'
            locCredential.CredentialBlobSize = len(value)
            locCredential.CredentialBlob = ctypes.cast(locBuffer, ctypes.POINTER(ctypes.c_ubyte))
            locCredential.Persist = 2
            locCredential.UserName = storage_key
            if not locApi.write(ctypes.byref(locCredential), 0):
                raise AIxCredentialException(f'Windows CredWrite failed with error {locApi.last_error()}.')
        finally:
            ctypes.memset(locBuffer, 0, ctypes.sizeof(locBuffer))

    def delete(self, storage_key: str) -> None:
        locApi = self._require_api()
        if not locApi.delete(self._target(storage_key), 1, 0):
            locError = locApi.last_error()
            if locError != 1168:
                raise AIxCredentialException(f'Windows CredDelete failed with error {locError}.')
