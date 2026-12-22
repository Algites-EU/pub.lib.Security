package eu.algites.lib.security.credentials.core.inheritance.standard;

import eu.algites.lib.security.credentials.core.AIngCredentialType_1;
import eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolver;
import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfiles_1;
import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfileType_1;
import eu.algites.lib.security.credentials.core.impl.AIcgdConfigurationType_1;
import eu.algites.lib.security.credentials.core.impl.AIcgdConfigurationEntryType_1;
import eu.algites.lib.security.credentials.core.impl.intf.AIigdCredentialProfileType_1;
import eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderResolutionContext;
import eu.algites.lib.factory.cpdiscovery.AIaCategoryProviderFactory;
import eu.algites.lib.factory.cpdiscovery.AIxCategoryProviderUnavailableException;
import eu.algites.lib.factory.cpdiscovery.impl.standard.AIcCategoryProviderRegistry;
import eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolverFactory;
import eu.algites.lib.security.credentials.core.AIigConfigurationValueType_1;
import eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1;
import eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantIntegerValue2_1;
import eu.algites.lib.data.smartdataobject.AIxSdoMergeKeyConflictException;
import org.testng.Assert;
import org.testng.annotations.DataProvider;
import org.testng.annotations.Test;
import java.util.List;

/** Tests both the provider SPI and the actual staged Security merge semantics. */
public final class AItcDefaultCredentialProfilesInheritanceResolverTest {
    private static AIcgdCredentialProfileType_1 profile(String aId, AIngCredentialType_1 aType) {
        var locProfile = new AIcgdCredentialProfileType_1();
        locProfile.setId(aId);
        if (aType != null) locProfile.setType(aType);
        return locProfile;
    }

    @SuppressWarnings("unchecked")
    private static List<AIigdCredentialProfileType_1<?>> items(AIcgdCredentialProfiles_1 aProfiles) {
        return (List<AIigdCredentialProfileType_1<?>>) (List<?>) aProfiles.getProfileList();
    }

    private static AIcgdCredentialProfiles_1 root(AIcgdCredentialProfileType_1... aProfiles) {
        var locResult = new AIcgdCredentialProfiles_1();
        for (var locProfile : aProfiles) items(locResult).add(locProfile);
        return locResult;
    }

    private static AIigdCredentialProfileType_1<?> find(AIcgdCredentialProfiles_1 aRoot, String aId) {
        return aRoot.getProfileList().stream().filter(locItem -> aId.equals(locItem.getId())).findFirst().orElseThrow();
    }

    @Test
    public void factoryIdentityAndTypedCreation() {
        var locFactory = new AIcDefaultCredentialProfilesInheritanceResolverFactory();
        var locMetadata = locFactory.getClass().getAnnotation(AIaCategoryProviderFactory.class);
        Assert.assertEquals(locMetadata.providerId(), "algites-default");
        Assert.assertEquals(locMetadata.categories(), new String[] {"credential-profiles"});
        Assert.assertEquals(locFactory.getImplementationInterfaceType(), AIiCredentialProfilesInheritanceResolver.class);
        Assert.assertEquals(locFactory.getContextInterfaceType(), AIiCategoryProviderResolutionContext.class);
        Assert.assertSame(locFactory.createInstance("credential-profiles", null),
                          locFactory.createInstance("credential-profiles", null));
        Assert.expectThrows(IllegalArgumentException.class,
                            () -> locFactory.createInstance("unrelated", null));
    }

    @Test
    public void nestedLayersInheritTypeAndPreserveInputs() {
        var locItem = profile("publishing", AIngCredentialType_1.BASIC);
        var locProfilesToBeOverridden = root(locItem);
        var locOverridingProfiles = root(profile("publishing", null), profile("artifact", AIngCredentialType_1.BEARER));
        var locResult = new AIcDefaultCredentialProfilesInheritanceResolver().resolve(locProfilesToBeOverridden, locOverridingProfiles);
        Assert.assertEquals(items(locResult).size(), 2);
        Assert.assertEquals(find(locResult, "publishing").getType(), AIngCredentialType_1.BASIC);
        Assert.assertEquals(find(locResult, "artifact").getType(), AIngCredentialType_1.BEARER);
        Assert.assertNotSame(find(locResult, "publishing"), locItem);
        Assert.assertNotSame(find(locResult, "artifact"), find(locOverridingProfiles, "artifact"));
        Assert.assertEquals(items(locProfilesToBeOverridden).size(), 1);
    }

    @Test
    public void explicitTypeChangeReplacesOldConfiguration() {
        var locExistingProfile = profile("publishing", AIngCredentialType_1.BASIC);
        var locConfiguration = new AIcgdConfigurationType_1();
        var locOldEntry = new AIcgdConfigurationEntryType_1(); locOldEntry.setName("Username");
        @SuppressWarnings("unchecked")
        List<Object> locEntries = (List<Object>) (List<?>) locConfiguration.getEntryList();
        locEntries.add(locOldEntry);
        locExistingProfile.setConfiguration(locConfiguration);
        var locProfilesToBeOverridden = root(locExistingProfile);
        var locOverridingProfiles = root(profile("publishing", AIngCredentialType_1.BEARER));
        var locResult = new AIcDefaultCredentialProfilesInheritanceResolver().resolve(locProfilesToBeOverridden, locOverridingProfiles);
        Assert.assertEquals(find(locResult, "publishing").getType(), AIngCredentialType_1.BEARER);
        Assert.assertNull(find(locResult, "publishing").getConfiguration());
        Assert.assertNotNull(find(locProfilesToBeOverridden, "publishing").getConfiguration());
    }

    @Test
    public void matchingEntriesAreReplacedByNameWithoutChangingInputs() {
        var locBaseProfile = profile("publishing", AIngCredentialType_1.BASIC);
        var locOriginalConfiguration = new AIcgdConfigurationType_1();
        var locUsername = new AIcgdConfigurationEntryType_1();
        locUsername.setName("Username");
        locUsername.setChoice(new eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1("root"));
        var locTimeout = new AIcgdConfigurationEntryType_1();
        locTimeout.setName("Timeout");
        locTimeout.setChoice(new eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1("old"));
        @SuppressWarnings("unchecked")
        List<Object> locOriginalEntries = (List<Object>) (List<?>) locOriginalConfiguration.getEntryList();
        locOriginalEntries.add(locUsername);
        locOriginalEntries.add(locTimeout);
        locBaseProfile.setConfiguration(locOriginalConfiguration);

        var locOverridingProfile = profile("publishing", null);
        var locOverridingConfiguration = new AIcgdConfigurationType_1();
        var locOverriddenEntry = new AIcgdConfigurationEntryType_1();
        locOverriddenEntry.setName("Username");
        locOverriddenEntry.setChoice(new eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1("artifact"));
        @SuppressWarnings("unchecked")
        List<Object> locOverridingEntries = (List<Object>) (List<?>) locOverridingConfiguration.getEntryList();
        locOverridingEntries.add(locOverriddenEntry);
        locOverridingProfile.setConfiguration(locOverridingConfiguration);

        var locMerged = new AIcDefaultCredentialProfilesInheritanceResolver()
                .resolve(root(locBaseProfile), root(locOverridingProfile));
        var locEffective = find(locMerged, "publishing").getConfiguration().getEntryList();
        Assert.assertEquals(locEffective.size(), 2);
        Assert.assertEquals(((eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1)
                locEffective.get(0).getChoice()).getStringValue(), "artifact");
        Assert.assertEquals(((eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1)
                locEffective.get(1).getChoice()).getStringValue(), "old");
        Assert.assertEquals(((eu.algites.lib.security.credentials.core.AIigConfigurationValueTypeVariantStringValue1_1)
                locUsername.getChoice()).getStringValue(), "root");
    }

    @Test
    public void serviceLoaderRegistrationIsVisible() {
        var locFound = java.util.ServiceLoader.load(
                eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderFactory.class)
                .stream().map(java.util.ServiceLoader.Provider::get)
                .filter(locItem -> locItem instanceof eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolverFactory)
                .anyMatch(locItem -> locItem instanceof AIcDefaultCredentialProfilesInheritanceResolverFactory);
        Assert.assertTrue(locFound, "Default credential inheritance SPI is missing from META-INF/services");
    }

    private static AIcgdConfigurationEntryType_1 entry(String aName, AIigConfigurationValueType_1 aChoice) {
        var locEntry = new AIcgdConfigurationEntryType_1();
        locEntry.setName(aName);
        locEntry.setChoice(aChoice);
        return locEntry;
    }

    @SuppressWarnings("unchecked")
    private static AIcgdCredentialProfileType_1 configured(String aId, AIngCredentialType_1 aType,
            AIcgdConfigurationEntryType_1... aEntries) {
        var locProfile = profile(aId, aType);
        var locConfiguration = new AIcgdConfigurationType_1();
        var locEntries = (List<Object>) (List<?>) locConfiguration.getEntryList();
        for (var locEntry : aEntries) locEntries.add(locEntry);
        locProfile.setConfiguration(locConfiguration);
        return locProfile;
    }

    private static eu.algites.lib.security.credentials.core.AIigConfigurationEntryType_1 findEntry(
            AIigdCredentialProfileType_1<?> aProfile, String aName) {
        return aProfile.getConfiguration().getEntryList().stream()
                .filter(locEntry -> aName.equals(locEntry.getName())).findFirst().orElseThrow();
    }

    private static String stringValue(AIigdCredentialProfileType_1<?> aProfile, String aName) {
        return ((AIigConfigurationValueTypeVariantStringValue1_1) findEntry(aProfile, aName).getChoice()).getStringValue();
    }

    @Test
    public void threeLayersReplaceWholeChoiceAndDetachEveryLayer() {
        var locBase = root(configured("publishing", AIngCredentialType_1.BASIC,
                entry("Username", new AIigConfigurationValueTypeVariantStringValue1_1("root")),
                entry("Timeout", new AIigConfigurationValueTypeVariantIntegerValue2_1(42L))),
                profile("untouched", AIngCredentialType_1.BEARER));
        var locIntermediate = root(configured("publishing", null,
                entry("Username", new AIigConfigurationValueTypeVariantStringValue1_1("set"))));
        var locOverriding = root(configured("publishing", null,
                entry("Timeout", new AIigConfigurationValueTypeVariantStringValue1_1("new"))),
                profile("artifact-only", AIngCredentialType_1.API_KEY));
        var locResolver = new AIcDefaultCredentialProfilesInheritanceResolver();
        var locStage1 = locResolver.resolve(locBase, locIntermediate);
        var locFinal = locResolver.resolve(locStage1, locOverriding);
        Assert.assertEquals(locFinal.getProfileList().stream().map(locProfile -> locProfile.getId())
                .collect(java.util.stream.Collectors.toSet()), java.util.Set.of("publishing", "untouched", "artifact-only"));
        var locPublishing = find(locFinal, "publishing");
        Assert.assertEquals(locPublishing.getType(), AIngCredentialType_1.BASIC);
        Assert.assertEquals(locPublishing.getConfiguration().getEntryList().size(), 2);
        Assert.assertEquals(stringValue(locPublishing, "Username"), "set");
        Assert.assertEquals(stringValue(locPublishing, "Timeout"), "new");
        for (var locRoot : List.of(locBase, locStage1))
            Assert.assertEquals(((AIigConfigurationValueTypeVariantIntegerValue2_1)
                    findEntry(find(locRoot, "publishing"), "Timeout").getChoice()).getIntegerValue(), Long.valueOf(42));
        Assert.assertNotSame(locPublishing, find(locBase, "publishing"));
        Assert.assertNotSame(locPublishing.getConfiguration(), find(locBase, "publishing").getConfiguration());
        Assert.assertNotSame(find(locFinal, "artifact-only"), find(locOverriding, "artifact-only"));
    }

    @Test
    public void explicitTypeChangeKeepsOnlyTheOverridingConfiguration() {
        var locBase = root(configured("shared", AIngCredentialType_1.BASIC,
                entry("Username", new AIigConfigurationValueTypeVariantStringValue1_1("secret"))));
        var locOverriding = root(configured("shared", AIngCredentialType_1.BEARER,
                entry("Token", new AIigConfigurationValueTypeVariantStringValue1_1("replacement"))));
        var locResult = new AIcDefaultCredentialProfilesInheritanceResolver().resolve(locBase, locOverriding);
        Assert.assertEquals(find(locResult, "shared").getType(), AIngCredentialType_1.BEARER);
        Assert.assertEquals(find(locResult, "shared").getConfiguration().getEntryList().stream()
                .map(locEntry -> locEntry.getName()).toList(), List.of("Token"));
        Assert.assertEquals(stringValue(find(locResult, "shared"), "Token"), "replacement");
        Assert.assertEquals(find(locBase, "shared").getType(), AIngCredentialType_1.BASIC);
    }

    @Test
    public void absentOverridingFieldsPreserveBaseTypeAndEntries() {
        var locBase = root(configured("one", AIngCredentialType_1.BASIC,
                entry("X", new AIigConfigurationValueTypeVariantStringValue1_1("A"))));
        var locResult = new AIcDefaultCredentialProfilesInheritanceResolver().resolve(locBase, root(profile("one", null)));
        Assert.assertEquals(find(locResult, "one").getType(), AIngCredentialType_1.BASIC);
        Assert.assertEquals(stringValue(find(locResult, "one"), "X"), "A");
    }

    @DataProvider(name = "missingLayers")
    public Object[][] missingLayers() {
        return new Object[][] {{"aProfilesToBeOverridden"}, {"aOverridingProfiles"}};
    }

    @Test(dataProvider = "missingLayers")
    public void missingLayerIsRejectedWithoutMutatingTheOtherLayer(String aMissingArgument) {
        var locValid = root(profile("one", AIngCredentialType_1.BASIC));
        var locResolver = new AIcDefaultCredentialProfilesInheritanceResolver();
        var locError = Assert.expectThrows(NullPointerException.class, () -> locResolver.resolve(
                aMissingArgument.equals("aProfilesToBeOverridden") ? null : locValid,
                aMissingArgument.equals("aOverridingProfiles") ? null : locValid));
        Assert.assertTrue(locError.getMessage().contains(aMissingArgument));
        Assert.assertEquals(locValid.getProfileList().size(), 1);
        Assert.assertEquals(find(locValid, "one").getType(), AIngCredentialType_1.BASIC);
    }

    @Test
    public void overridingLayerWinsAndResultMutationCannotLeakIntoEitherInput() {
        var locBase = root(configured("publishing", AIngCredentialType_1.BASIC,
                entry("Username", new AIigConfigurationValueTypeVariantStringValue1_1("base"))));
        var locOverriding = root(configured("publishing", null,
                entry("Username", new AIigConfigurationValueTypeVariantStringValue1_1("override"))));
        var locResult = new AIcDefaultCredentialProfilesInheritanceResolver().resolve(locBase, locOverriding);
        Assert.assertEquals(stringValue(find(locResult, "publishing"), "Username"), "override");
        ((AIcgdConfigurationEntryType_1) findEntry(find(locResult, "publishing"), "Username")).setName("EffectiveUsername");
        Assert.assertEquals(stringValue(find(locBase, "publishing"), "Username"), "base");
        Assert.assertEquals(stringValue(find(locOverriding, "publishing"), "Username"), "override");
    }

    @Test
    public void registrySelectsDefaultProviderAndUnregistrationRemovesIt() {
        var locRegistry = new AIcCategoryProviderRegistry();
        var locLoader = getClass().getClassLoader();
        locRegistry.registerClassLoaderFactories(locLoader);
        Assert.assertEquals(locRegistry.getAvailableProviderIds(AIiCredentialProfilesInheritanceResolverFactory.class,
                "credential-profiles"), java.util.Set.of("algites-default"));
        var locSelected = locRegistry.getInstance(AIiCredentialProfilesInheritanceResolverFactory.class,
                "credential-profiles", (AIiCategoryProviderResolutionContext) null);
        Assert.assertSame(locSelected, locRegistry.getInstance(AIiCredentialProfilesInheritanceResolverFactory.class,
                "credential-profiles", (AIiCategoryProviderResolutionContext) null));
        locRegistry.unregisterClassLoaderFactories(locLoader);
        Assert.expectThrows(AIxCategoryProviderUnavailableException.class, () -> locRegistry.getInstance(
                AIiCredentialProfilesInheritanceResolverFactory.class, "credential-profiles",
                (AIiCategoryProviderResolutionContext) null));
    }

    @Test
    public void duplicateEntryNameIsRejectedWithoutChangingInput() {
        var locOverriding = root(configured("publishing", null,
                entry("Token", new AIigConfigurationValueTypeVariantStringValue1_1("first")),
                entry("Token", new AIigConfigurationValueTypeVariantStringValue1_1("second"))));
        var locError = Assert.expectThrows(AIxSdoMergeKeyConflictException.class,
                () -> new AIcDefaultCredentialProfilesInheritanceResolver().resolve(root(), locOverriding));
        Assert.assertEquals(locError.getKeyId(), "Name");
        Assert.assertEquals(locError.getKeyValue(), "Token");
        Assert.assertEquals(find(locOverriding, "publishing").getConfiguration().getEntryList().size(), 2);
    }

}
