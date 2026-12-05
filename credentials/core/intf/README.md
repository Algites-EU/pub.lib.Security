# Credential core interfaces

Technology-neutral credential contracts shared by Algites credential providers, stores, tools, and build integrations.

The module defines named credential profiles and credential types, credential fields and value sources, and the parsed `CredentialDocument` model used for complete multi-profile documents.

The credential document model is serialization-neutral. JSON and YAML use the existing map-shaped profile representation; XML uses `CredentialDocument/Profile[@Id]` while mapping to the same logical model. Version-1 schema definitions and their generated DO/SDO types are provided by [`core/model`](../model/README.md).

Credential profile inheritance is resolved through
`AIiCredentialProfilesInheritanceResolver` and its specialized CPDiscovery factory,
`AIiCredentialProfilesInheritanceResolverFactory` (category `credential-profiles`).
The interface has no mandatory implementation; the default provider lives in
`credentials/core/inheritance/default` and the Java/Python convenience bundle is
`credentials/core/defaultimpl`.

Both Java and Python use the same precedence rule. Java accepts
`resolve(aProfilesToBeOverridden, aOverridingProfiles)`; Python accepts
`resolve(aProfilesToBeOverridden, aOverridingProfiles)`. Explicit values in the second
argument take precedence over matching values in the first. Absent values
inherit from the base layer. The result is independent of both input graphs.

The artifact exports `credentials/core/model` and General's
`factory.cpdiscovery.intf` through `product_api`. The generated model and schema
resources are owned by `core/model`, not by this interface artifact. Java packages
and Python namespaces are unchanged. The model dependency supplies the generated
SDO types before this artifact is compiled; it has no dependency on this artifact.

Java tests use TestNG and Python tests use pytest, both declared as
`develop_implementation` under their respective native dependency kinds.
