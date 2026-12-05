# secretservicestore

Freedesktop Secret Service backend for the credential store SPI.

Python uses SecretStorage directly over D-Bus. It shares Java's
`Algites Credentials` collection, attributes `application=Algites` and
`storage-key=<storage-key>`, and Base64 encoding of binary values. Reads and
deletes do not create an absent collection; writes may create it. Availability
checks do not create collections or display unlock prompts.

The Python provider is registered through the
`eu.algites.lib.security.credentials.stores` entry-point group. Other platforms
report `UNSUPPORTED_PLATFORM` before importing SecretStorage.

Java and Python both avoid creating a missing collection during reads/deletes;
writes may create it. A dismissed collection unlock remains an error. Java
backend boundary tests use package-private API injection with the same public
no-argument ServiceLoader providers, so the suite runs without a desktop bus.
