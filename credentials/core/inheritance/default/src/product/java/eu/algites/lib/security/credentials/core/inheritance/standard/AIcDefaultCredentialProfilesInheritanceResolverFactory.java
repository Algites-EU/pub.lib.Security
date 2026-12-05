package eu.algites.lib.security.credentials.core.inheritance.standard;

import eu.algites.lib.factory.cpdiscovery.AIaCategoryProviderFactory;
import eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderResolutionContext;
import eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolver;
import eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolverFactory;

/** ServiceLoader-discovered default inheritance resolver factory. */
@AIaCategoryProviderFactory(providerId = "algites-default", categories = {"credential-profiles"})
public final class AIcDefaultCredentialProfilesInheritanceResolverFactory
        implements AIiCredentialProfilesInheritanceResolverFactory {
    private final AIiCredentialProfilesInheritanceResolver resolver =
            new AIcDefaultCredentialProfilesInheritanceResolver();

    public AIcDefaultCredentialProfilesInheritanceResolverFactory() { }

    @Override public Class<AIiCredentialProfilesInheritanceResolver> getImplementationInterfaceType() {
        return AIiCredentialProfilesInheritanceResolver.class;
    }
    @Override public Class<AIiCategoryProviderResolutionContext> getContextInterfaceType() {
        return AIiCategoryProviderResolutionContext.class;
    }
    @Override public AIiCredentialProfilesInheritanceResolver createInstance(
            String aCategory, AIiCategoryProviderResolutionContext aContext) {
        if (!CATEGORY.equals(aCategory))
            throw new IllegalArgumentException("Unsupported credential inheritance category: " + aCategory);
        if (aContext != null)
            throw new IllegalArgumentException("Default credential inheritance resolver does not accept a context");
        return resolver;
    }
}
