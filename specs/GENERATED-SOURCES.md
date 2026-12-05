# Generated source conventions for Security

## Source ownership

The credential contract definitions are authored in
`credentials/core/model/src/product/{jsondefs,yamldefs,xmldefs}/` with their
publication metadata sidecars. JSONDEFS and YAMLDEFS schema identities use
`x-algites-schema-id` (string) and `x-algites-schema-version` (positive integer),
without a `$` prefix. A JSON Schema dialect is selected by `$schema`; this is
distinct from the `$schema` property of a concrete credential document.

The four Security JSONDEFS/YAMLDEFS schemas in `credentials/core/model` require
the Algites Defs Codegen 2020-12 dialect because they use the
`x-algites-defscodegen-key` and/or `x-algites-defscodegen-choice` annotations.
Other source definitions without Codegen annotations should use the Algites
Common Defs 2020-12 dialect. Source schemas retain logical IDs and versions
when their JSON/YAML representation changes.

## Compiler and generated outputs

The canonical Defs Codegen creates read-only DataObject interfaces, and the
SDO Codegen creates the matching writable interfaces and concrete
implementations in Java and Python. The source generator and naming profile
own generated method and class names; handwritten sources must never edit
`src/product/java.gen` or `src/product/python.gen` to change an API.
Likewise `*.extgen` is a self-hosting ABI seed only for configured compiler
artifacts, not a general-purpose user-edited source root.

The current shared bootstrap discovers source schemas from artifact descriptors,
generates through the standard Defs and SDO CLIs, and then uses native Gradle
compilation and Python distribution staging. Product resource roots are
`src/product/config` plus only the matching `config.java` or `config.python`.
`src/develop/config*` is development/test-only. Java tests run with TestNG under
Gradle's test lifecycle. The precise source, dependency and cleanup behavior is
specified in [`devops/bootstrap/README.md`](../devops/bootstrap/README.md).

To prepare without Cloudsmith upload:

```sh
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=source \
  bash devops/bootstrap/bootstrap.sh --prepare-only
```

Cleanup is opt-in unless a repository-specific bootstrap specialization declares
otherwise. Passing `--cleanup-output-folder-before-generation=true` removes
selected generated output trees and regenerates their contents. Schema sidecars,
authored source definitions and handwritten implementations are not generated
outputs and must not be deleted by that cleanup.

## Pending typed credential configuration design

`CONFIGURATION-CHOICE-PROTOTYPE.md` at the repository root documents an
**unresolved experiment**, not the committed public Credential API contract.
It records cross-format problems involving `xs:key` inherited attributes,
named XML choices and JSON/YAML maps. The existing handwritten credential
configuration API continues to use its published string-valued mapping until
an explicit API change, generator parity and full build validation are agreed.
The prototype must not be treated as a completed migration merely because
schema syntax tests pass.
