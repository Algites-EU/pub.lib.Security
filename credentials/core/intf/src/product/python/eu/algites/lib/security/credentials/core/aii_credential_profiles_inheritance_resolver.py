"""Independent resolution of ordered Security CredentialProfiles layers."""
from __future__ import annotations
from eu.algites.lib.common.techbase.aic_abstract_interface_meta import AIcAbstractInterfaceMeta
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from eu.algites.lib.security.credentials.core.impl.aicgd_credential_profiles_1 import AIcgdCredentialProfiles_1

class AIiCredentialProfilesInheritanceResolver(ABC, metaclass=AIcAbstractInterfaceMeta, abstract=True):
    @abstractmethod
    def resolve(self, aProfilesToBeOverridden: AIcgdCredentialProfiles_1,
                aOverridingProfiles: AIcgdCredentialProfiles_1) -> AIcgdCredentialProfiles_1:
        """Resolve base profiles with a higher-priority overriding layer.

        Explicit values in aOverridingProfiles take precedence over matching
        values in aProfilesToBeOverridden; absent values inherit from aProfilesToBeOverridden.
        Neither input may be None. Return a detached result without mutating
        either input.
        """
