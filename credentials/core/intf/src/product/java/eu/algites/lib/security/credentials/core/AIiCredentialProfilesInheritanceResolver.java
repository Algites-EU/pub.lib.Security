package eu.algites.lib.security.credentials.core;

import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfiles_1;

/** Resolves base credential profiles with an overriding profile layer.
 * Explicit values in {@code aOverridingProfiles} take precedence over matching
 * values in {@code aProfilesToBeOverridden}; absent values inherit from that layer.
 * Implementations must not mutate either input. The returned graph is independent of them.
 */
public interface AIiCredentialProfilesInheritanceResolver {
    /** Resolve the effective profile configuration. Neither argument may be null.
     * @param aProfilesToBeOverridden lower-priority profiles providing inherited values
     * @param aOverridingProfiles higher-priority profiles whose explicit values take precedence
     * @return detached effective profiles
     */
    AIcgdCredentialProfiles_1 resolve(AIcgdCredentialProfiles_1 aProfilesToBeOverridden,
                                    AIcgdCredentialProfiles_1 aOverridingProfiles);
}
