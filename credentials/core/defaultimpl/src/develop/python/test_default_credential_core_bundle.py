"""Integration checks for an installed aggregate and its transitive providers."""
from importlib import metadata

import pytest


@pytest.fixture
def installed_bundle():
    try:
        return metadata.distribution('eu-algites-pub-lib-security-credentials-core-defaultimpl')
    except metadata.PackageNotFoundError:
        pytest.skip('Install the built aggregate and its dependencies for distribution integration tests.')


def test_aggregate_requires_api_runtime_and_default_provider(installed_bundle):
    requirements = installed_bundle.requires or ()
    for suffix in ('intf', 'impl', 'inheritance-default'):
        dependency = 'eu-algites-pub-lib-security-credentials-core-' + suffix
        assert any(requirement.startswith(dependency + '==') for requirement in requirements)


def test_aggregate_discovers_all_store_backends_without_opening_them(installed_bundle):
    from eu.algites.lib.security.credentials.core.impl.standard.aic_credential_store_provider import AIcCredentialStoreProvider
    entries = metadata.entry_points().select(group=AIcCredentialStoreProvider.ENTRY_POINT_GROUP)
    stores = [entry.load()() for entry in entries]
    assert {store.id for store in stores} >= {
        'windows-credential-manager', 'macos-keychain', 'freedesktop-secret-service'}
    assert len(AIcCredentialStoreProvider()._stores) >= 3


def test_aggregate_discovers_default_inheritance_algorithm(installed_bundle):
    from eu.algites.lib.factory.cpdiscovery.impl.standard.aic_category_provider_registry import AIcCategoryProviderRegistry
    from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver_factory import AIiCredentialProfilesInheritanceResolverFactory
    from eu.algites.lib.security.credentials.core.impl.aicgd_credential_profiles_1 import AIcgdCredentialProfiles_1
    registry = AIcCategoryProviderRegistry()
    registry.register_entry_point_factories()
    resolver = registry.get_instance(AIiCredentialProfilesInheritanceResolverFactory,
                                    'credential-profiles', None, 'algites-default')
    base_profiles, overriding_profiles = AIcgdCredentialProfiles_1(), AIcgdCredentialProfiles_1()
    effective = resolver.resolve(aProfilesToBeOverridden=base_profiles, aOverridingProfiles=overriding_profiles)
    assert effective is not base_profiles and effective is not overriding_profiles
    assert len(effective.getProfileList()) == 0
