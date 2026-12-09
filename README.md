# Algites Security Libraries

Reusable, technology-neutral security libraries for the Algites ecosystem.

> Public Algites project.

---

## 📦 Overview

This repository contains reusable **security library artifacts** shared by Algites build tooling, frameworks, services, applications, and other products.

The repository is technology-neutral at repository level. Individual artifacts declare the TechnologyKinds they provide, and one artifact may provide multiple technology implementations while sharing the same business model and namespace.

Security integrations that are specific to a tool or build environment belong in `pub.tool.Security`; AAC adapters belong in the AAC framework. This repository owns the reusable security contracts and implementations underneath those integrations.

---

## 🧱 Modules & Structure

The repository is organized into security domains. Each domain may contain several independently distributed artifacts.

```text
.
├── README.md
└── credentials/
    ├── README.md
    ├── modustro-artifact-set.yml
    ├── coreintf/
    │   └── src/
    │       ├── product/
    │       │   ├── java/
    │       │   ├── python/
    │       │   └── jsondefs/
    │       └── develop/
    │           ├── java/
    │           └── python/
    ├── coreimpl/
    │   └── src/
    │       ├── product/
    │       │   ├── java/
    │       │   └── python/
    │       └── develop/
    │           ├── java/
    │           └── python/
    ├── winstore/
    ├── macstore/
    └── secretservicestore/
```

`coreintf` and `coreimpl` are separate distribution artifacts, but this separation is intentionally not exposed in the business namespace. Their Java and Python implementations share:

```text
eu.algites.lib.security.credentials.core
```

Technology-neutral definitions use semantic SourceKinds such as `jsondefs`, `yamldefs`, `xmldefs`, or `config`; a generic `schema` SourceKind or `schema` package layer is not used.

---

## 🚀 Build

The supported repository build entry point is the **Algites Gradle lifecycle**:

```bash
./gradlew algitesBuild
```

Gradle coordinates all TechnologyKinds, shared definitions, validation, testing, packaging, and publication rules. Direct technology-specific repository builds are not a supported build mode.

---

### Native code generation and bootstrap consistency

The transitional standalone bootstrap now runs a mandatory, **fail-closed**
source-generation stage after publication planning and before compilation:

1. Verify that the explicitly selected Defs/SDO generators and naming resources
   are available. Local mode requires published `pub.tool.General` 1.1 artifacts
   under `$MODUSTRO_HOME/artifact-repos`. An explicit source checkout can be
   selected with `MODUSTRO_BOOTSTRAP_CODEGEN_SOURCE` for the Python stage.
2. Empty every `src/<branch>/java.gen` and `src/<branch>/python.gen` directory.
   **Do not clear `config.gen` or other non-technology outputs yet.** Never
   change handwritten `src/product/java`, `python`, or schema directories.
3. Generate fresh Defs contracts for Java/Python and Python SDO classes; the
   Java SDO CLI runs as a separate staged Gradle JavaExec task from the pinned
   `pub.tool.General` 1.1 Maven dependency after compiling the contracts.
4. Run the ordinary test, Maven and Python packaging, verification and
   publication stages only when all generators succeeded.

`--plan-only` remains non-mutating. `--prepare-only` produces and validates
local artifacts but never uploads to Cloudsmith. A missing generator or
unregistered generated directory is a hard error, never a reason to compile
stale `.gen` source files. The current Java SDO CLI version defaults to
`1.1-SNAPSHOT` and may be pinned using `MODUSTRO_BOOTSTRAP_CODEGEN_VERSION`.

The credentials XML representation uses **XSD 1.0** and `xs:all`, matching the
four optional, non-repeating credential properties of JSONDEFS/YAMLDEFS.
The requirement that at least one type be present is enforced by the Java
and Python `AIcCredentialDocument` validation after unmarshalling. The
XML schema cannot express that particular constraint with an `xs:all`
of four optional children. All credential-document parsers reject repeated
JSON/YAML object keys or duplicate XML credential elements.

### Standalone Security bootstrap (1.1)

Security products built with the current generators use the **1.1** release line
(`1.1-SNAPSHOT` for Java and unique `1.1.dev…` snapshot versions for Python).
The previously published **1.0** line is intentionally retained for consumers
built with the old generators; it is not replaced by this bootstrap.

A standalone, descriptor-driven bootstrap is available without loading the
unfinished Modustro Builder or remote Gradle settings plugin:

```bash
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=local bash devops/bootstrap/bootstrap.sh --plan-only
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=local bash devops/bootstrap/bootstrap.sh --prepare-only
# Only when ready to publish the verified artifacts to Cloudsmith:
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=remote bash devops/bootstrap/bootstrap.sh --upload
```

`--prepare-only` runs tests, builds and verifies the Maven publications, promotes
them to `~/.modustro/artifact-repos/java/maven`, builds and checks declared
Python wheels/sdists, and publishes those distributions to the local Python
Simple index under `~/.modustro/artifact-repos/python`. It does not upload to
Cloudsmith. The result manifests are stored in `build/run/bootstrap/<run-id>`.
The explicit modes `remote`, `local` and `source` control dependency sources,
not the publication destination. Both `MODUSTRO_HOME` and
`MODUSTRO_LOCAL_MAVEN_REPOSITORY` can change the local repository location.

`--plan-only` and both publication manifests derive their counts directly from
`modustro-artifact.yml` declarations. Unspecified Java/Python products are **not**
implicitly enabled. The locally staged JARs, POMs, Gradle metadata and source
JARs are verified before promotion. Full integration tests require Gradle 9.2.1
and the required upstream dependency artifacts.

The old `gradle/schema-bindings.gradle.kts` mechanism is historical and
still refers to the removed `AIcSchemaObjectBindingsGenerator` entry point.
The standalone bootstrap does **not** apply that obsolete script: it
uses the shared descriptor-driven Defs/SDO CLI orchestration. Do not edit
generated source files manually. See [generated source conventions](specs/GENERATED-SOURCES.md).

The current descriptors declare eight Java and eight Python products, including
`credentials/core/model`, `credentials/core/intf`, the core implementation,
inheritance provider, default aggregate and three OS-specific secure stores.

## 🔄 Continuous Integration (Algites CI)

This repository uses the **Algites unified GitHub Actions CI pipeline**; build, test, and publish rules are centralized.

For exact usage and naming of branches, see:
https://github.com/Algites-EU/pub.gov.Algites.specs/blob/main/ci/Algites-Github-CI-Policy.md

---

## 📥 Usage

Consumers should depend only on the security domain and artifacts required by their application. Tool-specific adapters are provided separately by `pub.tool.Security`.

### Credentials

The `credentials` module set provides the common credential model, resolution implementation, and optional operating-system secure-store backends.

- `credentials/core/model` — Java + Python generated credential model and canonical JSON, YAML and XML definitions.
- `credentials/core/intf` — Java + Python credential profile, value, provider, and store contracts; exports the model as `product_api`.
- `credentials/core/impl` — Java + Python credential document, environment, resolver, codec, and secure-store selection implementation.
- `credentials/core/inheritance/default` — default replaceable inheritance provider.
- `credentials/core/defaultimpl` — aggregate exporting the API and providing default implementations.
- `credentials/winstore` — Java + Python Windows Credential Manager backend.
- `credentials/macstore` — Java + Python macOS Keychain backend.
- `credentials/secretservicestore` — Java + Python Freedesktop Secret Service backend.

The core artifacts deliberately share the same business namespace even though they are distributed separately. Python uses PEP 420 namespace packages, so independently distributed artifacts must not collide on final module or resource paths.

The canonical credential JSON definitions are located under:

```text
credentials/core/model/src/product/jsondefs/eu/algites/lib/security/credentials/core/
```

Build tools, CLI tools, AAC applications, catalog services, and other products may therefore use the same credential model without making the credential subsystem build-specific.

---

## 🛠 Development

Typical workflow:

```bash
git clone https://github.com/Algites-EU/pub.lib.Security.git
cd pub.lib.Security
./gradlew algitesBuild
```

Follow the Algites artifact, source-layout, technology, and naming conventions defined by `pub.gov.Algites`. In particular, distribution boundaries such as `coreintf` and `coreimpl` must not be copied mechanically into business package namespaces.

---

## 🤝 Contributing

Contributions are welcome.

Please:
- open an issue to discuss changes,
- follow the Algites coding, artifact, source-layout, and naming standards,
- keep reusable security functionality independent of particular tools and frameworks where possible,
- ensure CI passes before submitting a PR.

---

## 📜 License

This project is licensed under the terms of the license specified in the `LICENSE` file. Individual governed content may additionally reference applicable licenses through the repository licensing metadata.

---

## 🌍 About Algites

Algites develops platforms, tools, frameworks, libraries, and applications based on strong governance, modeling, and automation principles.

See:
- https://github.com/Algites-EU/pub.gov.Algites.specs

---

**© Algites**


### Generated schema contracts

Schema-owned `SCHEMA_FIELD_NAME___*` constants are declared on generated interface
contracts in the same package path as the canonical schema. Contracts and enums
are generated in `coreintf`; concrete dataclasses/records are generated in
`coreimpl`. Generated `.gen` and `.extgen` trees are ignored by Git and must never
be copied from another checkout or included in repository source archives.

```bash
./gradlew generateModustroSchemaBindings
./gradlew testModustroSchemaBindings
```

Build preparation and tests depend on generation. The JVM implementation of the
shared **pub.tool.General Defs Codegen** generator renders both Python and Java;
its updated version must be published before consuming these repositories.
See [the generated-source conventions](specs/GENERATED-SOURCES.md) for the
artifact split, cleanup of formerly tracked outputs, and CI verification.

