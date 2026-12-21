"""macOS Keychain generic passwords, compatible with the Java store's identity."""
from __future__ import annotations

import ctypes
import sys

from eu.algites.lib.security.credentials.core.aii_credential_store import AIiCredentialStore
from eu.algites.lib.security.credentials.core.aic_credential_store_availability import AIcCredentialStoreAvailability
from eu.algites.lib.security.credentials.core.ain_credential_store_availability_status import AInCredentialStoreAvailabilityStatus
from eu.algites.lib.security.credentials.core.aix_credential_exception import AIxCredentialException


class _MacApi:
    def __init__(self):
        locSecurity = ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
        locFoundation = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        locPointer = ctypes.c_void_p
        locPointerRef = ctypes.POINTER(locPointer)
        locUint = ctypes.c_uint32
        self.find = locSecurity.SecKeychainFindGenericPassword
        self.find.argtypes = [locPointer, locUint, ctypes.c_char_p, locUint, ctypes.c_char_p,
                              ctypes.POINTER(locUint), locPointerRef, locPointerRef]
        self.find.restype = ctypes.c_int32
        self.add = locSecurity.SecKeychainAddGenericPassword
        self.add.argtypes = [locPointer, locUint, ctypes.c_char_p, locUint, ctypes.c_char_p,
                             locUint, locPointer, locPointerRef]
        self.add.restype = ctypes.c_int32
        self.modify = locSecurity.SecKeychainItemModifyAttributesAndData
        self.modify.argtypes = [locPointer, locPointer, locUint, locPointer]
        self.modify.restype = ctypes.c_int32
        self.delete = locSecurity.SecKeychainItemDelete
        self.delete.argtypes = [locPointer]
        self.delete.restype = ctypes.c_int32
        self.free = locSecurity.SecKeychainItemFreeContent
        self.free.argtypes = [locPointer, locPointer]
        self.free.restype = ctypes.c_int32
        self.release = locFoundation.CFRelease
        self.release.argtypes = [locPointer]
        self.release.restype = None


class AIcMacCredentialStore(AIiCredentialStore):
    SERVICE = b'eu.algites.credentials'

    def __init__(self):
        self._api = None

    @property
    def id(self) -> str:
        return 'macos-keychain'

    @property
    def priority(self) -> int:
        return 100

    def availability(self) -> AIcCredentialStoreAvailability:
        if sys.platform != 'darwin':
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.UNSUPPORTED_PLATFORM,
                'macOS Keychain is available only on macOS.')
        try:
            self._get_api()
        except (OSError, AttributeError):
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.MISSING_DEPENDENCY,
                'macOS Security framework could not be loaded.')
        return AIcCredentialStoreAvailability.available('macOS Keychain is available.')

    def _get_api(self):
        if self._api is None:
            self._api = _MacApi()
        return self._api

    def _require_api(self):
        locAvailability = self.availability()
        if not locAvailability.is_available:
            raise AIxCredentialException(locAvailability.message)
        return self._get_api()

    @staticmethod
    def _success(aOperation, aStatus):
        if aStatus != 0:
            raise AIxCredentialException(f'{aOperation} failed with OSStatus {aStatus}.')

    def _find(self, aApi, storage_key, aLength=None, aData=None, aItem=None):
        locAccount = storage_key.encode('utf-8')
        return aApi.find(None, len(self.SERVICE), self.SERVICE, len(locAccount), locAccount,
                        aLength, aData, aItem)

    def read(self, storage_key: str) -> bytes | None:
        locApi = self._require_api()
        locLength, locData = ctypes.c_uint32(), ctypes.c_void_p()
        locStatus = self._find(locApi, storage_key, ctypes.byref(locLength), ctypes.byref(locData))
        if locStatus == -25300:
            return None
        self._success('SecKeychainFindGenericPassword', locStatus)
        try:
            return ctypes.string_at(locData, locLength.value)
        finally:
            locApi.free(None, locData)

    def write(self, storage_key: str, value: bytes) -> None:
        locApi = self._require_api()
        locItem = ctypes.c_void_p()
        locStatus = self._find(locApi, storage_key, aItem=ctypes.byref(locItem))
        if locStatus not in (0, -25300):
            self._success('SecKeychainFindGenericPassword', locStatus)
        locBuffer = ctypes.create_string_buffer(value, max(1, len(value)))
        try:
            if locStatus == 0:
                self._success('SecKeychainItemModifyAttributesAndData',
                              locApi.modify(locItem, None, len(value), locBuffer))
            else:
                locAccount = storage_key.encode('utf-8')
                self._success('SecKeychainAddGenericPassword', locApi.add(
                    None, len(self.SERVICE), self.SERVICE, len(locAccount), locAccount,
                    len(value), locBuffer, None))
        finally:
            ctypes.memset(locBuffer, 0, ctypes.sizeof(locBuffer))
            if locItem.value is not None:
                locApi.release(locItem)

    def delete(self, storage_key: str) -> None:
        locApi = self._require_api()
        locItem = ctypes.c_void_p()
        locStatus = self._find(locApi, storage_key, aItem=ctypes.byref(locItem))
        if locStatus == -25300:
            return
        self._success('SecKeychainFindGenericPassword', locStatus)
        try:
            self._success('SecKeychainItemDelete', locApi.delete(locItem))
        finally:
            locApi.release(locItem)
