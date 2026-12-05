# winstore

Windows Credential Manager backend for the credential store SPI.

Java uses JNA and Python uses the standard-library `ctypes` bindings to
`CredReadW`, `CredWriteW`, `CredDeleteW` and `CredFree` in Advapi32. Both store
binary blobs under `Algites/credential/<storage-key>` as generic credentials.
The Python provider is registered through the
`eu.algites.lib.security.credentials.stores` entry-point group. Importing or
constructing it on another platform does not load Advapi32.
