"""Secret Service with the Java store's collection, attributes, and Base64 wire value."""
from __future__ import annotations

import base64
import binascii
from contextlib import closing, contextmanager
import importlib
import os
import sys

from eu.algites.lib.security.credentials.core.aii_credential_store import AIiCredentialStore
from eu.algites.lib.security.credentials.core.aic_credential_store_availability import AIcCredentialStoreAvailability
from eu.algites.lib.security.credentials.core.ain_credential_store_availability_status import AInCredentialStoreAvailabilityStatus
from eu.algites.lib.security.credentials.core.aix_credential_exception import AIxCredentialException


class AIcSecretServiceCredentialStore(AIiCredentialStore):
    COLLECTION_LABEL = 'Algites Credentials'

    @property
    def id(self) -> str:
        return 'freedesktop-secret-service'

    @property
    def priority(self) -> int:
        return 100

    @staticmethod
    def _module():
        # Foreign-platform imports and discovery do not load a Linux D-Bus client.
        return importlib.import_module('secretstorage')

    def availability(self) -> AIcCredentialStoreAvailability:
        if sys.platform != 'linux':
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.UNSUPPORTED_PLATFORM,
                'Freedesktop Secret Service backend is enabled only on Linux.')
        if not (os.environ.get('DBUS_SESSION_BUS_ADDRESS') or os.environ.get('XDG_RUNTIME_DIR')):
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.SERVICE_UNAVAILABLE,
                'No desktop session D-Bus environment was detected.')
        try:
            locModule = self._module()
        except ImportError:
            return AIcCredentialStoreAvailability(
                AInCredentialStoreAvailabilityStatus.MISSING_DEPENDENCY,
                'The SecretStorage Python dependency is unavailable.')
        try:
            with closing(locModule.dbus_init()) as locConnection:
                if locModule.check_service_availability(locConnection):
                    return AIcCredentialStoreAvailability.available('Freedesktop Secret Service is available.')
        except Exception:
            pass
        return AIcCredentialStoreAvailability(
            AInCredentialStoreAvailabilityStatus.SERVICE_UNAVAILABLE,
            'No org.freedesktop.secrets provider is available in this desktop session.',
            ('Enable GNOME Keyring, KWallet/ksecretd, or KeePassXC Secret Service.',))

    @contextmanager
    def _collection(self, *, aCreate=False):
        locAvailability = self.availability()
        if not locAvailability.is_available:
            raise AIxCredentialException(locAvailability.message)
        locModule = self._module()
        try:
            with closing(locModule.dbus_init()) as locConnection:
                locCollection = next((locCandidate for locCandidate in locModule.get_all_collections(locConnection)
                                   if locCandidate.get_label() == self.COLLECTION_LABEL), None)
                if locCollection is None and aCreate:
                    locCollection = locModule.create_collection(locConnection, self.COLLECTION_LABEL)
                if locCollection is not None and locCollection.is_locked():
                    locCollection.unlock()
                    if locCollection.is_locked():
                        raise AIxCredentialException('Algites Secret Service collection remains locked.')
                yield locCollection
        except AIxCredentialException:
            raise
        except Exception as locException:
            raise AIxCredentialException('Cannot access the Algites Secret Service collection.') from locException

    @staticmethod
    def _attributes(storage_key):
        return {'application': 'Algites', 'storage-key': storage_key}

    def read(self, storage_key: str) -> bytes | None:
        with self._collection() as locCollection:
            if locCollection is None:
                return None
            locItem = next(iter(locCollection.search_items(self._attributes(storage_key))), None)
            if locItem is None:
                return None
            if locItem.is_locked():
                locItem.unlock()
            try:
                return base64.b64decode(locItem.get_secret(), validate=True)
            except (ValueError, binascii.Error) as locException:
                raise AIxCredentialException('Stored Algites Secret Service value is not valid Base64 data.') from locException

    def write(self, storage_key: str, value: bytes) -> None:
        with self._collection(aCreate=True) as locCollection:
            locCollection.create_item('Algites credential ' + storage_key, self._attributes(storage_key),
                                   base64.b64encode(value), replace=True, content_type='text/plain')

    def delete(self, storage_key: str) -> None:
        with self._collection() as locCollection:
            if locCollection is not None:
                for locItem in locCollection.search_items(self._attributes(storage_key)):
                    locItem.delete()
