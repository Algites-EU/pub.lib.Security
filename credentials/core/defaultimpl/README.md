# Default credential core aggregate

Java and Python dependency bundle for the Security credential core. Its descriptor
exports `credentials/core/intf` (and its transitive `core/model`) as `product_api`, and includes `core/impl` and
`core/inheritance/default` as `product_implementation` dependencies.

Use this bundle as a single application dependency when the standard credential
inheritance algorithm is desired. For a custom algorithm, use `core/impl` and a
replacement CPDiscovery provider instead; install one provider of each identity.

The Java marker class and Python marker package keep the aggregate a conventional
artifact in both technologies. They do not initialize providers or access stores.

The Python distribution is
`eu-algites-pub-lib-security-credentials-core-defaultimpl`. It pulls in the public
contracts, the credential runtime, and the default inheritance provider. The
runtime discovers Windows, macOS and Linux credential-store implementations
through the `eu.algites.lib.security.credentials.stores` entry-point group.
Foreign-platform backends remain importable and report `UNSUPPORTED_PLATFORM`.
Only the selected platform's API is loaded. Credential-store availability and
the inheritance algorithm are independent; using inheritance does not require
an available desktop secret store.

For a replacement Python inheritance algorithm, install `core/impl` and its
replacement provider distribution instead of this aggregate and its default
provider. The factory contract and `credential-profiles` category stay the same.
