# Default CredentialProfiles inheritance resolver

This artifact provides Java and Python implementations of the `algites-default` CPDiscovery provider for the
`credential-profiles` category. It depends only on the Security credential
contracts and General SDO/CPDiscovery infrastructure; Modustro is responsible
for arranging repository, artifact-set, and artifact layers in order.

The resolver accepts `resolve(aProfilesToBeOverridden, aOverridingProfiles)` in Java and
`resolve(aProfilesToBeOverridden, aOverridingProfiles)` in Python. The second argument has
higher priority: its explicit values override matching values from the first
argument. Absent values inherit from the base profiles. Neither input is mutated.

The resolver returns a detached effective CredentialProfiles graph. Each
higher-priority profile is matched by `Id`. If `Type` is absent or unchanged,
all other explicitly set values override/inherit through the general SDO merge.
An explicit change of `Type` replaces the whole profile, dropping the prior
configuration. Configuration `Entry` elements are matched by `Name`; a matching
entry replaces the entire tagged `Choice` value, not just an individual variant
field. Newly declared profiles are appended in the overriding layer's order.

**Current code-generation metadata caveat:** the XML `ConfigurationEntryByName`
key is attached to the containing `Configuration` field. Existing generated
`ConfigurationType.EntryList` does not expose a registered index for that key.
For this reason the default resolver explicitly merges these entries by name,
checks uniqueness, and then uses general staged SDO merge for the remaining
fields. This avoids changing generated sources or the shared bootstrap engine.
A separate Defs/SDO metadata fix may eventually remove this adaptation.

Java registration: `src/product/config.java/META-INF/services/`
`eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderFactory`.

Python registration: `src/develop/config.python/pyproject-entry-points.toml`.

Python applications discover the installed provider through the standard registry:

```python
from eu.algites.lib.factory.cpdiscovery.impl.standard.aic_category_provider_registry import AIcCategoryProviderRegistry
from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver_factory import AIiCredentialProfilesInheritanceResolverFactory

locRegistry = AIcCategoryProviderRegistry()
locRegistry.register_entry_point_factories()
locResolver = locRegistry.get_instance(
    AIiCredentialProfilesInheritanceResolverFactory,
    AIiCredentialProfilesInheritanceResolverFactory.CATEGORY,
    None,
)
locEffectiveProfiles = locResolver.resolve(
    aProfilesToBeOverridden=locRepositoryProfiles,
    aOverridingProfiles=locArtifactProfiles,
)
```

Do not install this provider together with another provider of the same identity.
In both technologies, an application that supplies a replacement algorithm can
depend on `core/impl` plus its replacement provider, instead of the
`core/defaultimpl` bundle.
