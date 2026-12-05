package eu.algites.lib.security.credentials.core.defaultimpl;

import eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderFactory;
import eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolverFactory;
import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfiles_1;
import eu.algites.lib.security.credentials.core.AIiCredentialStore;
import eu.algites.lib.security.credentials.core.impl.standard.AIcCredentialStoreProvider;
import java.util.List;
import java.util.Set;
import java.util.ServiceLoader;
import org.testng.Assert;
import org.testng.annotations.Test;

/** Verifies that the aggregate supplies a discoverable and usable inheritance provider. */
public final class AItcCredentialCoreDefaultBundleTest {
    @Test
    public void defaultBundleDiscoversInheritanceProvider() {
        var locFactory = ServiceLoader.load(AIiCategoryProviderFactory.class).stream()
                .map(ServiceLoader.Provider::get)
                .filter(AIiCredentialProfilesInheritanceResolverFactory.class::isInstance)
                .map(AIiCredentialProfilesInheritanceResolverFactory.class::cast)
                .findFirst().orElseThrow();
        var locResolver = locFactory.createInstance(
                AIiCredentialProfilesInheritanceResolverFactory.CATEGORY, null);
        var locProfilesToBeOverridden = new AIcgdCredentialProfiles_1();
        var locOverridingProfiles = new AIcgdCredentialProfiles_1();
        var locEffectiveProfiles = locResolver.resolve(locProfilesToBeOverridden, locOverridingProfiles);
        Assert.assertNotSame(locEffectiveProfiles, locProfilesToBeOverridden);
        Assert.assertNotSame(locEffectiveProfiles, locOverridingProfiles);
        Assert.assertTrue(locEffectiveProfiles.getProfileList().isEmpty());
    }

    @Test
    public void nativeDependencyModelRequiresApiRuntimeAndDefaultProvider() {
        String locApiText = System.getProperty("modustro.test.apiDependencies");
        String locRuntimeText = System.getProperty("modustro.test.runtimeDependencies");
        Assert.assertNotNull(locApiText, "The standard Gradle test task must provide its API dependency model");
        Assert.assertNotNull(locRuntimeText, "The standard Gradle test task must provide its runtime dependency model");
        var locApi = Set.of(locApiText.split(","));
        var locRuntime = Set.of(locRuntimeText.split(","));
        Assert.assertTrue(locApi.contains("pub.lib.Security_credentials.core.intf"));
        Assert.assertFalse(locApi.contains("pub.lib.Security_credentials.core.impl"));
        Assert.assertFalse(locApi.contains("pub.lib.Security_credentials.core.inheritance.default"));
        Assert.assertTrue(locRuntime.containsAll(Set.of("pub.lib.Security_credentials.core.intf",
                "pub.lib.Security_credentials.core.impl", "pub.lib.Security_credentials.core.inheritance.default")));
        Assert.assertFalse(locRuntime.contains("testng"), "TestNG must not be a product runtime dependency");
    }

    @Test
    public void aggregateDiscoversAllStoreBackendsWithoutOpeningThem() {
        var locIds = ServiceLoader.load(AIiCredentialStore.class).stream()
                .map(ServiceLoader.Provider::get).map(AIiCredentialStore::getId)
                .collect(java.util.stream.Collectors.toSet());
        Assert.assertTrue(locIds.containsAll(Set.of("windows-credential-manager", "macos-keychain", "freedesktop-secret-service")));
        Assert.assertNotNull(new AIcCredentialStoreProvider());
        Assert.assertTrue(new AIcCredentialStoreProvider(List.of()).getStoreAvailabilities().isEmpty());
    }
}
