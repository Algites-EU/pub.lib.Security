from eu.algites.lib.common.techbase.aic_abstract_interface_meta import AIcAbstractInterfaceMeta
from abc import ABC, abstractmethod

from eu.algites.lib.security.credentials.core.aic_credential import AIcCredential
from eu.algites.lib.security.credentials.core.aic_credential_profile import AIcCredentialProfile


class AIiCredentialProvider(ABC, metaclass=AIcAbstractInterfaceMeta, abstract=True):
    """Resolves a complete credential profile from one runtime source."""

    @abstractmethod
    def resolve(self, profile: AIcCredentialProfile) -> AIcCredential | None:
        raise NotImplementedError
