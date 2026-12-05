package eu.algites.lib.security.credentials.core.inheritance.standard;

import eu.algites.lib.data.smartdataobject.AIiSdoMergePolicy;
import eu.algites.lib.data.smartdataobject.AInSdoMergeListStrategy;
import eu.algites.lib.data.smartdataobject.AInSdoMergeMatchedItemStrategy;
import eu.algites.lib.data.smartdataobject.AInSdoMergeObjectStrategy;
import eu.algites.lib.data.smartdataobject.AIxSdoMergeConflictException;
import eu.algites.lib.security.credentials.core.AIiCredentialProfilesInheritanceResolver;
import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfiles_1;
import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfileType_1;
import eu.algites.lib.security.credentials.core.impl.AIcgdConfigurationType_1;
import eu.algites.lib.security.credentials.core.impl.intf.AIigdConfigurationEntryType_1;
import eu.algites.lib.security.credentials.core.impl.intf.AIigdCredentialProfileType_1;
import java.util.Objects;
import java.util.HashSet;
import java.util.List;

/** Standard Security inheritance semantics layered on the generic SDO merge engine.
 * <p>Profile identity is {@code Id}. A changed explicit {@code Type} replaces the
 * entire profile; an unchanged or absent Type inherits the existing configuration.
 * Configuration Entry identity is {@code Name}; matching entries replace their
 * entire Choice value instead of recursively merging tagged-union alternatives.
 */
public final class AIcDefaultCredentialProfilesInheritanceResolver
        implements AIiCredentialProfilesInheritanceResolver {
    private static final AIiSdoMergePolicy POLICY = new AIiSdoMergePolicy() {
        @Override public AInSdoMergeListStrategy listStrategy(String aPath, boolean aMapped) {
            // Security's XSD locates ConfigurationEntryByName on the enclosing
            // Configuration field. The generated EntryList currently has no
            // registered index; entries are merged explicitly before SDO merge.
            if (aPath.endsWith("EntryList")) return AInSdoMergeListStrategy.REPLACE;
            return aMapped ? AInSdoMergeListStrategy.MERGE_BY_KEY
                          : AInSdoMergeListStrategy.APPEND_DISTINCT;
        }
        @Override public AInSdoMergeObjectStrategy objectStrategy(String aPath) {
            return aPath.endsWith(".Configuration")
                    ? AInSdoMergeObjectStrategy.REPLACE : AInSdoMergeObjectStrategy.RECURSIVE;
        }
        @Override public String mergeKeyId(String aPath) {
            if (aPath.equals("ProfileList")) return "UniqueProfileId";
            if (aPath.endsWith("EntryList")) return "ConfigurationEntryByName";
            return null;
        }
        @Override public AInSdoMergeMatchedItemStrategy matchedItemStrategy(String aPath) {
            return aPath.endsWith("EntryList") ? AInSdoMergeMatchedItemStrategy.REPLACE
                                               : AInSdoMergeMatchedItemStrategy.RECURSIVE;
        }
    };

    /** Immutable, stateless resolver. */
    public AIcDefaultCredentialProfilesInheritanceResolver() { }

    @Override public AIcgdCredentialProfiles_1 resolve(AIcgdCredentialProfiles_1 aProfilesToBeOverridden,
                                                         AIcgdCredentialProfiles_1 aOverridingProfiles) {
        Objects.requireNonNull(aProfilesToBeOverridden, "aProfilesToBeOverridden");
        Objects.requireNonNull(aOverridingProfiles, "aOverridingProfiles");
        // Both inputs remain independent of the output even when nested references are overridden.
        AIcgdCredentialProfiles_1 locResult = aProfilesToBeOverridden.deepClone();
        for (AIigdCredentialProfileType_1<?> locInheritedProfile : locResult.getProfileList()) {
            validateEntryNames(locInheritedProfile.getConfiguration(), locInheritedProfile.getId());
        }
        // A detached overriding layer is required because the Security-specific
        // Entry-by-Name composition must not mutate the caller's source.
        AIcgdCredentialProfiles_1 locOverridingLayer = aOverridingProfiles.deepClone();
        for (AIigdCredentialProfileType_1<?> locOverridingProfile : locOverridingLayer.getProfileList()) {
            String locProfileId = locOverridingProfile.getId();
            if (locProfileId == null)
                throw new AIxSdoMergeConflictException("ProfileList", "Credential profile Id is required", null);
            validateEntryNames(locOverridingProfile.getConfiguration(), locProfileId);
            AIigdCredentialProfileType_1<?> locExistingProfile = null;
            for (AIigdCredentialProfileType_1<?> locCandidateProfile : locResult.getProfileList()) {
                if (locProfileId.equals(locCandidateProfile.getId())) { locExistingProfile = locCandidateProfile; break; }
            }
            if (locExistingProfile == null) continue;
            if (locOverridingProfile._isPresent_Type() && !Objects.equals(locExistingProfile.getType(), locOverridingProfile.getType())) {
                // Type change invalidates all inherited configuration entries.
                locResult.getProfileList().remove(locExistingProfile);
            } else if (locOverridingProfile._isPresent_Configuration() && locOverridingProfile.getConfiguration() != null &&
                    locExistingProfile.getConfiguration() != null) {
                // XSD key metadata is currently attached to the enclosing field,
                // not EntryList. Assemble that nested list by Name explicitly,
                // then delegate the remaining graph merge to generic SDO.
                var locMergedConfiguration =
                        ((AIcgdConfigurationType_1) locExistingProfile.getConfiguration()).deepClone();
                mergeEntriesByName(locMergedConfiguration, locOverridingProfile.getConfiguration(), locProfileId);
                ((AIcgdCredentialProfileType_1) locOverridingProfile).setConfiguration(locMergedConfiguration);
            }
        }
        locResult.mergeReferencesFrom(locOverridingLayer, POLICY);
        return locResult;
    }

    private static void validateEntryNames(
            eu.algites.lib.security.credentials.core.AIigConfigurationType_1 aConfiguration, String aProfileId) {
        if (aConfiguration == null) return;
        var locNames = new HashSet<String>();
        for (var locEntry : aConfiguration.getEntryList()) {
            String locName = locEntry.getName();
            if (locName == null || !locNames.add(locName))
                throw new AIxSdoMergeConflictException("ProfileList[" + aProfileId + "].Configuration.EntryList",
                        "Missing or duplicate Configuration Entry.Name: " + locName, null);
        }
    }

    @SuppressWarnings("unchecked")
    private static void mergeEntriesByName(AIcgdConfigurationType_1 aTarget,
            eu.algites.lib.security.credentials.core.AIigConfigurationType_1 aSource, String aProfileId) {
        validateEntryNames(aTarget, aProfileId);
        List<AIigdConfigurationEntryType_1> locItems =
                (List<AIigdConfigurationEntryType_1>) (List<?>) aTarget.getEntryList();
        for (var locIncoming : aSource.getEntryList()) {
            int locPosition = -1;
            for (int locIndex = 0; locIndex < locItems.size(); locIndex++) {
                if (locIncoming.getName().equals(locItems.get(locIndex).getName())) { locPosition = locIndex; break; }
            }
            // All incoming items come from a deep clone of the overriding layer.
            var locValue = (AIigdConfigurationEntryType_1) locIncoming;
            if (locPosition < 0) locItems.add(locValue);
            else locItems.set(locPosition, locValue);
        }
    }

}
