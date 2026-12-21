"""Specialized CPDiscovery factory SPI for the inheritance resolver."""
from eu.algites.lib.factory.cpdiscovery.aii_category_provider_factory import AIiCategoryProviderFactory
from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver import AIiCredentialProfilesInheritanceResolver
from eu.algites.lib.factory.cpdiscovery.aii_category_provider_resolution_context import AIiCategoryProviderResolutionContext

class AIiCredentialProfilesInheritanceResolverFactory(
        AIiCategoryProviderFactory[AIiCredentialProfilesInheritanceResolver,
                                   AIiCategoryProviderResolutionContext], abstract=True):
    CATEGORY = 'credential-profiles'
