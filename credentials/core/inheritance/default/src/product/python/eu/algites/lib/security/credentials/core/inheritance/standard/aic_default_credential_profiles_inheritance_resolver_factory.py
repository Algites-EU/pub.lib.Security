"""CPDiscovery factory for the stateless Security profile inheritance algorithm."""
from eu.algites.lib.factory.cpdiscovery.category_provider_factory import category_provider_factory
from eu.algites.lib.factory.cpdiscovery.aii_category_provider_resolution_context import AIiCategoryProviderResolutionContext
from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver import AIiCredentialProfilesInheritanceResolver
from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver_factory import AIiCredentialProfilesInheritanceResolverFactory
from .aic_default_credential_profiles_inheritance_resolver import AIcDefaultCredentialProfilesInheritanceResolver

@category_provider_factory(provider_id='algites-default', categories=('credential-profiles',))
class AIcDefaultCredentialProfilesInheritanceResolverFactory(AIiCredentialProfilesInheritanceResolverFactory):
    def __init__(self):
        self._resolver = AIcDefaultCredentialProfilesInheritanceResolver()

    def get_implementation_interface_type(self) -> type[AIiCredentialProfilesInheritanceResolver]:
        return AIiCredentialProfilesInheritanceResolver

    def get_context_interface_type(self) -> type[AIiCategoryProviderResolutionContext]:
        return AIiCategoryProviderResolutionContext

    def create_instance(self, category: str, context: AIiCategoryProviderResolutionContext) -> AIiCredentialProfilesInheritanceResolver:
        if category != self.CATEGORY:
            raise ValueError('Unsupported credential inheritance category: ' + str(category))
        if context is not None:
            raise ValueError('Default credential inheritance resolver does not accept a context')
        return self._resolver
