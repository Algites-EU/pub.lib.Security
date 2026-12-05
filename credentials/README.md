# Credentials library subsystem

The credential library is a reusable security subsystem. It defines non-secret credential profiles, typed credential values, provider chains, a provider-independent credential document, persistent secure-store contracts, and OS-specific secure-store backends.

Supported credential types are `basic`, `bearer`, `api_key`, and `certificate`. Supported value sources are `direct_value`, `file_content`, `secret_content`, and `environment_variable_content`.

The universal credential document is carried through `ALGITES_DEVOPS_BUILD_REPOSITORY_CREDENTIALS`. `_TMP_ALGITES_CREDENTIAL_SECRETS_JSON` is an optional provider context for exact-name `secret_content` materialization; it is not a second credential format.

Credential enum values and document properties are intentionally distinct. Type/source enum values use lower snake case (`api_key`, `secret_content`), while Algites document properties use UpperCamelCase (`ApiKey`, `Username`, `Source`, `Value`).

`credentials/core/model`, `credentials/core/intf` and `credentials/core/impl` publish Java and Python products. The model owns all schema definitions and generated DO/SDO sources; `core/intf` exports the model. Both technologies use the same business namespace `eu.algites.lib.security.credentials.core`.

The OS stores are currently Java-only. This is intentional: multi-TechnologyKind support is declared per artifact, not per repository, and additional Python store implementations can be added when a runtime use case requires them.

## XSD 1.0 credential variant cardinality

`credential-document_1.xsd` uses `xs:all` for `ProfileType` to mirror the
JSONDEFS/YAMLDEFS `profileValues` object: `Basic`, `Bearer`, `ApiKey`, and
`Certificate` are independent optional properties, each present zero or one
time. Order is immaterial. Multiple different mechanisms can coexist under
one profile ID; consumers select the requested mechanism explicitly.

The JSON/YAML `minProperties: 1` constraint has no direct `xs:all` equivalent
in XSD 1.0, so `AIcCredentialDocument` validates a nonempty map of types at
runtime. The XSD is kept at version 1.0 without `xs:assert`.

The XSD-only global `ProfileIdType` in `credential-profiles_1.xsd` is called
`CredentialProfileIdType` to avoid two distinct generated contracts with the
same nominal name when both XSD documents share a package.

The `credential-document_1` XMLDEFS, JSONDEFS and YAMLDEFS sources
represent the same `CredentialDocument` business contract. XML declares a
root `xs:element` named `CredentialDocument`; JSONDEFS/YAMLDEFS declare
`$defs.CredentialDocument` and reference it from the document root. The
Defs Codegen therefore does not need a root-name override. The corresponding
source files, publication paths and logical schema ID all use
`credential-document` consistently. `x-algites-defscodegen-root-type-name`
remains a supported *optional* override for other source contracts.
