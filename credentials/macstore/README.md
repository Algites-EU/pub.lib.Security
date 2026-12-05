# macstore

macOS Keychain backend for the credential store SPI.

Java uses JNA and Python uses standard-library `ctypes` bindings to the same
Security framework generic-password API. Both identify items by the service
`eu.algites.credentials` and the UTF-8 storage key as account, and preserve
binary values. The Python provider is registered through the
`eu.algites.lib.security.credentials.stores` entry-point group. Native framework
loading is deferred until the backend is used on macOS.
