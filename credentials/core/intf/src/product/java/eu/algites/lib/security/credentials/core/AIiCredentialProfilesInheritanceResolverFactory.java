package eu.algites.lib.security.credentials.core;

import eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderFactory;
import eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderResolutionContext;

/** CPDiscovery SPI for an interchangeable credential-profiles inheritance algorithm. */
public interface AIiCredentialProfilesInheritanceResolverFactory
        extends AIiCategoryProviderFactory<AIiCredentialProfilesInheritanceResolver,
                                             AIiCategoryProviderResolutionContext> {
    String CATEGORY = "credential-profiles";
}
